// Repository keys are game addresses. Reinsert them after relocation so
// lookups in the new process start in the correct bucket.
extern "C" void FEStateReindex() {
    auto& table = g_Repository;
    if (!table.m_count) return;
    using Entry = dwi::hash_map<char*, char*>::entry;
    auto* items = static_cast<Entry*>(__builtin_alloca(sizeof(Entry) * table.m_count));
    unsigned n = 0;
    for (unsigned i = 0; i < table.m_capacity; ++i) {
        auto& item = table.m_table[i];
        if (item.key == (char*)-1) continue;
        items[n++] = item;
        item.key = (char*)-1;
    }
    table.m_count = 0;
    for (unsigned i = 0; i < n; ++i)
        table.insert(items[i].key, items[i].value);
}
