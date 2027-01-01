#include <llvm/Passes/PassBuilder.h>
#include <llvm/Plugins/PassPlugin.h>
#include <llvm/IR/IRBuilder.h>
#include <llvm/IR/IntrinsicInst.h>
#include <llvm/Transforms/Utils/ModuleUtils.h>

using namespace llvm;

namespace {
// Preserve compiler knowledge of statically initialized pointer fields, including
// fields in packed records. The linker resolves these field addresses for us.
void collect(const DataLayout& dl, GlobalVariable& base, Constant* c, uint64_t off,
             SmallVectorImpl<Constant*>& out) {
    if (c->isNullValue() || isa<UndefValue>(c)) return;
    Type* t = c->getType();
    if (t->isPointerTy() ||
        (isa<ConstantExpr>(c) && cast<ConstantExpr>(c)->getOpcode() == Instruction::PtrToInt)) {
        auto& ctx = base.getContext();
        auto* where = ConstantExpr::getGetElementPtr(Type::getInt8Ty(ctx), &base,
                                                     ConstantInt::get(Type::getInt64Ty(ctx), off));
        out.push_back(where);
    } else if (auto* st = dyn_cast<StructType>(t)) {
        const auto* layout = dl.getStructLayout(st);
        for (unsigned i = 0; i < st->getNumElements(); ++i)
            if (auto* val = c->getAggregateElement(i))
                collect(dl, base, val, off + layout->getElementOffset(i), out);
    } else if (auto* a = dyn_cast<ArrayType>(t)) {
        if (!a->getElementType()->isAggregateType() && !a->getElementType()->isPointerTy()) return;
        size_t stride = dl.getTypeAllocSize(a->getElementType());
        for (unsigned i = 0; i < a->getNumElements(); ++i)
            if (auto* val = c->getAggregateElement(i)) collect(dl, base, val, off + stride * i, out);
    }
}

struct Track : PassInfoMixin<Track> {
    PreservedAnalyses run(Module& m, ModuleAnalysisManager&) {
        auto& ctx = m.getContext();
        auto* ptr = PointerType::getUnqual(ctx);
        auto* i64 = Type::getInt64Ty(ctx);
        auto* none = Type::getVoidTy(ctx);
        auto record = m.getOrInsertFunction("FEStatePointer", none, ptr, ptr);
        auto copy = m.getOrInsertFunction("FEStateCopy", none, ptr, ptr, i64);
        // Only the game module has a writable image in the snapshot.
        SmallVector<Constant*, 512> fields;
        if (m.getSourceFileName().find("/platform/src/") == std::string::npos) {
            for (auto& g : m.globals()) {
                if (!g.hasInitializer() || g.isThreadLocal() || g.getName().starts_with("llvm.")) continue;
                collect(m.getDataLayout(), g, g.getInitializer(), 0, fields);
            }
        }
        if (!fields.empty()) {
            auto* type = ArrayType::get(ptr, fields.size());
            auto* list = new GlobalVariable(m, type, true, GlobalValue::PrivateLinkage,
                                            ConstantArray::get(type, fields), "state_static");
            list->setSection("__DATA_CONST,__state_ptrs,regular,no_dead_strip");
            list->setAlignment(Align(8));
            appendToCompilerUsed(m, {list});
        }
        for (auto& f : m)
            for (auto& bb : f)
                for (auto& ins : bb) {
                    IRBuilder<> b(&ins);
                    if (auto* st = dyn_cast<StoreInst>(&ins)) {
                        Value *v = st->getValueOperand(), *dst = st->getPointerOperand();
                        if (v->getType()->isPointerTy())
                            b.CreateCall(record, {dst, v});
                        else if (auto* vt = dyn_cast<FixedVectorType>(v->getType());
                                 vt && vt->getElementType()->isPointerTy())
                            for (unsigned i = 0; i < vt->getNumElements(); ++i)
                                b.CreateCall(record, {b.CreateConstGEP1_64(ptr, dst, i),
                                                      b.CreateExtractElement(v, i)});
                        else if (v->getType() == i64 && isa<PtrToIntInst>(v))
                            b.CreateCall(record, {dst, b.CreateIntToPtr(v, ptr)});
                    } else if (auto* mc = dyn_cast<MemTransferInst>(&ins)) {
                        auto* n = mc->getLength();
                        if (auto* len = dyn_cast<ConstantInt>(n); len && len->getZExtValue() < 8) continue;
                        b.CreateCall(copy,
                                     {mc->getRawDest(), mc->getRawSource(), b.CreateZExtOrTrunc(n, i64)});
                    }
                }
        return PreservedAnalyses::none();
    }
};
} // namespace
extern "C" LLVM_ATTRIBUTE_WEAK PassPluginLibraryInfo llvmGetPassPluginInfo() {
    return {LLVM_PLUGIN_API_VERSION, "FrontlinePointers", LLVM_VERSION_STRING, [](PassBuilder& pb) {
                pb.registerPipelineStartEPCallback(
                    [](ModulePassManager& m, OptimizationLevel) { m.addPass(Track()); });
            }};
}
