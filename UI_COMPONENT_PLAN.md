# Automation Anywhere Connector — UI component plan

Источники: `Docs/session-notes/UI_COMPONENT_VOCABULARY.md`, `UI_INTERFACE_STANDARD.md`,
`concepts/panels.md`. Основано на функционале `automation-anywhere-connector`.

## 1. Компоненты

| Экран | Примитивы | Почему именно эти |
|---|---|---|
| Sidebar (left) | `ui.Column`(align="start") + `ui.Text`(Control Room URL) + `ui.Divider` + navigation `ui.ListItem`(Bots/Activities/Devices/Queues) + `ui.Button`("App settings") | Без карточек по стандарту. |
| Bot List (center, `center_overlay=True`) | `ui.Stats`(Running/Failed today/Devices online) + `ui.DataTable`(bot name, folder, last run status Badge; sortable) | `DataTable` — стандартный способ обзора TaskBots в Control Room. |
| Activity (run) List | `ui.Select`(param_name="status_filter") + `ui.DataTable`(bot, device/user, status Badge, start time; sortable) | Табличная история запусков ботов. |
| Activity Detail | Back-button + `ui.KeyValue`(bot/device/user/duration) + `ui.Alert`(variant="error", если есть error info) + `ui.Button`("Stop") | `Alert` — явное отображение ошибки, если активность провалилась. |
| Deploy Bot Dialog | `ui.Dialog`(title="Запустить бота?", content=`ui.Stack`([`ui.Select`(device_ids, multi через `ui.MultiSelect`), `ui.Input`(runAsUserIds)]), confirm_label="Запустить") | Запуск на явно выбранных устройствах требует подтверждения параметров через Dialog. |
| Work Queue List | `ui.DataTable`(queue name, item counts by status) → клик → Queue Item List | Обзор очередей с ключевыми счётчиками. |
| Queue Item List | `ui.DataTable`(reference, status Badge QUEUED/IN_PROGRESS/COMPLETED/FAILED; sortable) + `ui.Button`("Добавить item") | Управление элементами очереди. |
| Device List | `ui.DataTable`(hostname, status Badge available/busy/offline; sortable) | Обзор устройств-исполнителей (Bot Runners). |
| Credential Vault Viewer | `ui.DataTable`(name, owner — метаданные без значений) | Список credential-записей без утечки секретов (Automation Anywhere API их и не отдаёт). |
| App Settings | `ui.Accordion`([Connections+Disconnect, Base URL/Username]) | Централизованные настройки по стандарту. |

## 2. User flow (валидно по panel lifecycle)

1. **SESSION INIT** → `__panel__aa_sidebar` рендерит Control Room URL + разделы,
   `auto_action` открывает Bot List.
2. Bot List: клик на бота → Deploy Bot Dialog (MultiSelect устройств) → confirm
   вызывает `deploy_bot` → `refresh_panels` на Activity List.
3. Activity List: клик на строку → Activity Detail (тот же center handler,
   параметр `activity_id`) → "Stop" — прямой Call.
4. Work Queue List → клик на очередь → Queue Item List (параметр `queue_id`).
5. App Settings — единственная точка входа через кнопку в сайдбаре.

## 3. Экраны (конкретно, по файлам `panels.py`)

1. `aa_sidebar` (`slot="left"`) — навигация, App settings button.
2. `aa_center` (`slot="center"`, `center_overlay=True`) — параметризован `view`
   (bots/activities/activity_detail/queues/queue_items/devices/credentials).
3. `aa_settings` (`slot="center"`, `panels_settings.py`) — Accordion с
   Connections/Base URL/Username.
