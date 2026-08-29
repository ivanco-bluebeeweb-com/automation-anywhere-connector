# Automation Anywhere Connector — идеальный первый запуск

Источник: `ONBOARDING_FIRST_LAUNCH_STANDARD.md`. Целевой пользователь: RPA Center of
Excellence менеджер/оператор ботов на Control Room.

## 1. Credential type
Control Room URL (self-hosted/cloud) + username + api_key.

## 2. Идеальный флоу
1. **Первое открытие** — `Empty` со ссылкой на "Control Room > Administration > API
   Keys" + объяснение, что нужен именно API key конкретного пользователя, не пароль.
2. **Форма** — control_room_url (placeholder показывает и cloud, и on-prem формат) +
   username + api_key (password-type), все с лейблами.
3. **После успеха** — сводка по устройствам (доступно/занято) и активным ботам
   (running/failed) сразу.
4. **Device pool insight** — идеально: сразу видно, сколько лицензий на устройства
   используется из общего пула — критично для RPA CoE менеджера, который следит за
   утилизацией дорогих RPA-лицензий.
5. **Ошибка "user locked/disabled"** — конкретное сообщение, если пользователь
   заблокирован в Control Room (частая причина отказа, отличная от неверного ключа).
6. **Bot failure drill-down** — при показе списка упавших ботов — прямая ссылка/кнопка
   на просмотр лога конкретного запуска, не просто статус "failed" без контекста.

## 3. Разница с реализацией сейчас
См. `UI_COMPONENT_PLAN.md` §0.
