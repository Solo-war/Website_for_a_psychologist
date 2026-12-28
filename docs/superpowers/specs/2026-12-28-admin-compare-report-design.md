# UC-07/UC-11 (Admin): Сравнение 2 протоколов (одного или разных клиентов) и единый PDF-отчёт

## Intent & Why
Психологу нужно сравнивать любые 2 сохранённых протокола — как одного пациента (динамика), так и двух разных пациентов — в одном экране и выгружать по ним единый PDF-отчёт.

## Architecture
- **UI выборки:** [AdminAllResultsView.vue](../../../Psyhology/src/components/AdminAllResultsView.vue) («Все результаты»), где уже доступны протоколы всех пациентов.
- **Перекрёстный выбор между фильтрами:** `selectedCompareItems` хранится отдельно от текущей таблицы (`[{ session_code, protocol_code, display_name, subject_code, tested_at }]`, до 2 элементов) и **не сбрасывается** при смене фильтров пациента/дат/архива или переключении страниц.
- **Сравнение на экране:** переиспользуется [ProtocolCompare.vue](../../../Psyhology/src/components/ProtocolCompare.vue) с опциональными пропсами `showSubjectMeta`, `canDownloadReport`, `isDownloadingReport`, `reportError` и событием `download-report`. При отличии `conditions` показывается неблокирующая заметка.
- **Единый PDF-отчёт:** новый маршрут `GET /api/admin/protocols/compare/report?session_a=...&session_b=...` (в `main.py` до `{session_code}`), рендер в `services.py:generate_compare_protocol_report(protocol_a, protocol_b)` с той же хронологической сортировкой (`tested_at` → `saved_at` → `session_code`), таблицей метрик, выделением лучшего значения и парным столбчатым графиком (`Figure` + `FigureCanvasAgg`).
