# Отчёт по лучшим практикам UI/UX для LLM chat-интерфейсов

**Проект:** Smart MCP Cloud Control Plane  
**Версия:** 0.1  
**Дата:** 28 мая 2026  
**Язык:** русский  
**Статус:** research draft for product, design and frontend handoff  
**Основание:** исследование внешних практик и текущий контекст `docs/UI_Dev_plan_1779902732056-crisp-panda.md`

---

## 1. Цель документа

Этот документ собирает лучшие практики проектирования и реализации LLM chat UI/UX для web-продуктов. Фокус не только на "чате как окне с сообщениями", а на полном пользовательском контуре:

- когда chat вообще уместен;
- как устроить onboarding, prompt input и follow-up flow;
- как показывать streaming outputs, sources, tool calls, approvals и errors;
- как не потерять trust, readability и control;
- как перевести всё это в реализуемую frontend-архитектуру для Smart MCP.

Документ особенно релевантен для Smart MCP, потому что текущий UI задуман как **governance-first agent workflow surface** на базе `assistant-ui`, а не как декоративный чат-виджет.

---

## 2. Короткий вывод

Если свести исследование к нескольким практическим тезисам, картина выглядит так:

1. **Чат полезен не всегда.** Он хорош для discovery, planning, iterative refinement и mixed-initiative workflows. Он плох как замена каждой таблицы, формы и dashboard surface. [4]
2. **LLM chat должен быть conversation-first, но не chat-only.** Лучшие интерфейсы совмещают thread, structured widgets, attachments, sources, approvals и side-by-side workspaces. [5][7][8]
3. **Первый экран обязан учить, а не восхищать.** Пользователь должен быстро понять, что система умеет, чего не умеет и с чего начать. Для этого работают general examples, prompt suggestions и contextual help. [1][2][3][5]
4. **Prompt input должен быть усилен controls.** Кнопки примеров, scoping, attachments, tone/output options и быстрые follow-ups снижают articulation barrier и делают ответы лучше. [2][5]
5. **Streaming не должен ломать чтение.** Нельзя уводить пользователя вниз по мере генерации. Если ответ длинный, интерфейс должен помогать читать сверху вниз, а не бороться с автоскроллом. [1]
6. **Output должен быть редактируемым и проверяемым.** Источники, цитаты, evidence, возможность правки, retry и comparison history важнее, чем "живой" стиль ответа. [5]
7. **Tool calls и approvals должны быть UI-поверхностями, а не текстом в сообщении.** Если агент вызвал tool, создал plan, попросил approval или вернул findings, это нужно показывать как structured card с состояниями и действиями. [5][7][8][9]
8. **Trust строится на прозрачности.** Пользователь должен видеть scope, sources, policy reasons, hidden capabilities, loading/error states и последствия действия. [1][5][7]
9. **Хороший LLM chat — это уже не только сообщения.** Это thread + artifacts + activity + human control loop. [5][7][8][9]
10. **Для Smart MCP правильный паттерн — “chat + evidence + action”.** Thread запускает workflow, а entity-rich UI справа и ниже превращает ответ в управляемый control-plane flow.

---

## 3. Источники и что из них важно

### 3.1. Nielsen Norman Group

NN/g даёт самую прикладную картину по реальному использованию AI chat в интерфейсах:

- AI chat не нужно внедрять ради факта внедрения; он должен решать конкретную user need. [4]
- Пользователю нужно заранее показать, что бот умеет, лучше через informative intro и suggested prompts. [1][3]
- Suggested prompts лучше давать в виде кнопок, а не текста, и обновлять их по контексту. [1][2]
- Длинные streaming responses нельзя автоскроллить к концу. [1]
- Для rich content полезны resize, save/share и визуальные карточки вместо одного текста. [1]
- Новым пользователям нужны general examples, короткий onboarding и contextual help; длинные tutorials и попапы работают плохо. [3]

### 3.2. Microsoft Learn / Copilot guidance

Microsoft хорошо формализует enterprise-grade generative UI:

- Пользователь должен оставаться "pilot", а AI — "copilot". Human control не декоративен. [5]
- Не стоит чрезмерно антропоморфизировать систему. [5]
- Хороший copilot UX строится как collaborative loop: user input -> output -> correction -> iteration. [5]
- Полезно показывать inputs и outputs рядом, хранить history, поддерживать editing и добавлять friction в чувствительных точках copy/share/commit. [5]
- Inline widgets должны быть компактными; сложные workflows лучше выводить в side-by-side workspace, не ломая conversation context. [7]
- Structured UI не должен дублировать текст модели и не должен пытаться стать "всем приложением внутри чата". [7]

### 3.3. assistant-ui

assistant-ui важен как практический implementation layer:

- Даёт готовые primitives для `Thread`, `Message`, `Composer`, `ThreadList`, attachments, suggestions и tool UI. [8][9]
- Поддерживает streaming, retries, markdown, code highlighting, keyboard shortcuts, voice dictation и accessibility из коробки. [8]
- Поддерживает generative UI для tool calls, JSON и inline human approvals. [8]
- Контекстная модель `thread -> message -> part -> tool -> suggestions -> attachments` хорошо совпадает с архитектурой Smart MCP. [9]

---

## 4. Когда chat подходит, а когда нет

## 4.1. Chat подходит, если задача:

- плохо укладывается в фиксированную форму;
- начинается с неструктурированного запроса;
- требует уточнений и нескольких итераций;
- комбинирует reasoning, retrieval, tools и explanation;
- должна сохранять пользовательский контекст между шагами;
- выигрывает от natural language вместо навигации по сложным меню. [4][5][6]

Примеры для Smart MCP:

- "Спланируй AWS architecture под бюджет $300";
- "Сравни два варианта deployment";
- "Поясни, почему tool скрыт policy engine";
- "Подготовь approval package для этого плана".

## 4.2. Chat не подходит как единственный интерфейс, если задача:

- требует плотной табличной аналитики;
- зависит от массового сканирования однотипных записей;
- лучше решается filters/sorting/grid UX;
- чувствительна к точности и повторяемости действий;
- требует длинного form-editing или сложной конфигурации. [4][7]

Примеры для Smart MCP:

- просмотр десятков audit events;
- сравнение security findings по severity и owner;
- review billing ledger;
- policy matrix по roles/capabilities.

Вывод простой: **chat должен быть entry point и orchestration surface, а не единственным режимом продукта**.

---

## 5. Информационная архитектура современного LLM chat UI

Лучшие LLM chat UI сегодня сходятся к одной модели:

```text
Thread / conversation
  +
Prompt controls / composer enhancements
  +
Structured response blocks
  +
Evidence / sources / tool state
  +
Persistent history
  +
Optional side-by-side workspace
```

## 5.1. Базовые поверхности

### A. Thread

Нужен для:

- естественного ввода intent;
- multi-turn уточнений;
- сохранения reasoning trail на уровне пользователя;
- follow-up действий.

### B. Structured blocks внутри thread

Нужны для:

- artifacts;
- tool-call results;
- source cards;
- approvals;
- quick actions;
- error recovery.

### C. Side panel или side-by-side workspace

Нужен для:

- глубокого review;
- редактирования generated outputs;
- сравнения версий;
- работы с длинными таблицами, code blocks, policies и findings. [7]

### D. Thread list / history

Нужен не как приятное дополнение, а как часть рабочей памяти продукта:

- повторное открытие сессии;
- возврат к предыдущему plan;
- сравнение outputs;
- continuity между prompt-driven и dashboard-driven flow. [5][9]

---

## 6. Onboarding и first-run UX

## 6.1. Что должен понять новый пользователь за первые 10–20 секунд

1. Что это за система.
2. Какие задачи она реально решает.
3. Какие есть ограничения.
4. С чего лучше начать.
5. Что делать, если ответ окажется не тем.

Это звучит очевидно, но именно тут многие LLM UI ломаются. Они показывают красивое пустое поле и надеются, что пользователь сам придумает правильный запрос. NN/g показывает, что для новых пользователей это слабая стратегия. [3]

## 6.2. Что работает лучше

### General task examples

Лучше работают broad prompts, а не экзотические примеры. [3]

Хорошо:

- "Plan an AI backend on AWS under $500/month"
- "Review this Terraform plan for IAM and public exposure"
- "Explain why this tool is blocked"

Плохо:

- слишком нишевые демонстрации;
- маркетинговые слоганы без объяснения полезности;
- длинные tutorials до первого действия. [3]

### Contextual help

Подсказки лучше давать в момент использования конкретной функции:

- attachment help — когда пользователь тянет файл;
- policy explanation — когда tool blocked;
- budget hint — когда user opens cost-oriented example.

Не стоит выкладывать всё сразу на первом экране. [3][5]

### Capability transparency

Нужно явно объяснять:

- supports attachments / does not support attachments;
- can reason over current artifact;
- cannot execute direct cloud apply;
- may require approval for risky actions.

Для Smart MCP это особенно важно, потому что продукт стоит на trust boundary между agent и cloud.

---

## 7. Input UX: как должен выглядеть хороший composer

## 7.1. Prompt field сам по себе уже недостаточен

Современный LLM composer обычно включает:

- многострочное поле ввода;
- prompt suggestions;
- attachments;
- scope controls;
- output controls;
- send/cancel state;
- disabled/loading/error behavior;
- keyboard shortcuts. [2][5][8]

## 7.2. Prompt controls

NN/g выделяет 4 основных роли prompt controls: discoverability, inspiration, constraints и followups. [2]

Практически это означает:

### 1. Discoverability

Пользователь должен видеть, что можно:

- приложить файл;
- выбрать environment;
- ограничить задачу AWS/Terraform/Security scope;
- запросить specific output format.

### 2. Inspiration

Suggested prompts и starters полезны, особенно для first run.

### 3. Constraints

Scope controls снижают неопределённость. Для Smart MCP это может быть:

- Cloud: AWS
- Mode: plan-only
- Output: ADR / Terraform / Security summary
- Budget: up to $300

### 4. Followups

После ответа полезны one-click действия:

- "Уточнить бюджет"
- "Сгенерировать Terraform"
- "Показать security findings"
- "Создать approval package"

## 7.3. Лучшие практики для prompt controls

- Использовать понятные labels и стандартные icons. [2]
- Не прятать важные controls в неочевидные меню. [2]
- Группировать controls по функции: context, output, actions. [2]
- Не повторять один и тот же follow-up, если пользователь его уже проигнорировал. [1]
- Давать suggestions кнопками, не заставляя человека перепечатывать текст. [1][2]

## 7.4. Multimodal input

Голос, attachments и structured subfields полезны не сами по себе, а когда реально уменьшают user effort. Microsoft отдельно рекомендует multimodal input как часть collaborative UX. [5]

Для Smart MCP MVP минимально достаточно:

- text;
- attachments для IaC/artifacts;
- быстрые prompt starters;
- optional voice dictation later, если будет доказанная ценность.

---

## 8. Output UX: как показывать ответы LLM

## 8.1. Текст — только один из слоёв ответа

Хороший ответ LLM UI почти всегда состоит из нескольких частей:

1. короткий summary;
2. structured result blocks;
3. evidence / sources / citations;
4. actions;
5. error/warning states;
6. optional full detail below fold.

Для Smart MCP ответ уровня "всё в одном markdown blob" будет слишком слабым. Лучше использовать pattern:

```text
Summary
Risk / mode badges
Artifacts
Cost / security cards
Tool actions
Evidence drawer
```

## 8.2. Streaming

Streaming полезен, потому что:

- снижает perceived latency;
- делает систему "живой";
- помогает на длинных ответах.

Но есть критический caveat: **не надо тащить пользователя вниз потоком текста**. NN/g прямо указывает, что autoscroll-to-end во время генерации ломает чтение. [1]

Практические правила:

- если пользователь внизу и ждёт ответ, можно мягко держать у низа;
- если пользователь уже читает верх сообщения, нельзя уводить viewport;
- для длинных outputs полезен jump-to-latest, а не агрессивный scroll lock;
- structured blocks лучше стримить по секциям, а не одной бесконечной простынёй.

## 8.3. Progressive disclosure

Не надо раскрывать всё сразу. [1][7]

Лучше:

- показать короткий verdict;
- раскрывать details по section;
- открывать full artifact в tab/drawer/panel;
- скрывать длинные logs/findings за expand.

Это особенно важно для:

- Terraform code;
- validation details;
- security findings evidence;
- policy traces;
- audit payloads.

## 8.4. Editable outputs

Microsoft рекомендует давать пользователю возможность править output. [5]

Для Smart MCP это означает:

- редактировать draft summary перед approval package;
- копировать и править Terraform snippets;
- менять prompt и быстро перегенерировать artifact;
- сохранять versions / previous outputs.

## 8.5. Save / share / export

Если ответ имеет operational value, его нужно сохранять и переиспользовать. NN/g указывает, что отсутствие save/share часто превращает хороший ответ в временный шум. [1]

Для Smart MCP полезны:

- copy summary;
- export artifact;
- open in PR comment flow;
- link to approval request;
- referenceable audit/event IDs.

---

## 9. Generative UI: tool calls, approvals и structured cards

## 9.1. Текст модели не должен притворяться приложением

Если tool call важен, его надо показывать как самостоятельный UI block, а не как кусок prose. Microsoft прямо пишет: widget должен дополнять conversation, а не дублировать её и не воспроизводить целое приложение внутри чата. [7]

## 9.2. Когда использовать inline structured cards

Inline cards хороши для:

- коротких previews;
- confirmations;
- action prompts;
- summary findings;
- one-step tool results. [7]

Примеры для Smart MCP:

- Tool Capsule summary;
- AWS account connected;
- cost estimate preview;
- approval required;
- security finding count;
- artifact generated.

## 9.3. Когда нужен side-by-side workspace

Более сложные задачи лучше выносить в отдельную рабочую область рядом с чатом. [7]

Для Smart MCP сюда попадают:

- Terraform review;
- security findings table;
- approval package assembly;
- long audit trace inspection;
- policy explanation + evidence.

## 9.4. Состояния structured blocks

Каждый такой блок должен иметь явные states:

- idle / available;
- loading;
- partial;
- success;
- blocked;
- expired;
- error;
- recovery available.

Нельзя рассчитывать, что модель опишет состояние словами достаточно точно. Системное состояние должно быть в UI. [7]

## 9.5. Human approval как first-class UI

Если approval — часть domain model, он должен жить как отдельная сущность:

- requester;
- agent;
- policy reason;
- cost impact;
- findings summary;
- status;
- evidence links.

Это идеально ложится на `assistant-ui` generative UI и tool cards. [8][9]

---

## 10. Trust, safety и explainability

## 10.1. Пользователь должен видеть, в каком режиме он находится

Для Smart MCP критично всегда показывать:

- read-only / plan-only / restricted;
- current workspace;
- current cloud scope;
- whether actions are simulated or real;
- need for approval;
- hidden capabilities.

## 10.2. Не переантропоморфизировать систему

Microsoft советует не делать из copilot псевдочеловека. [5]

Практически это значит:

- не делать overly human persona там, где нужна governance clarity;
- не маскировать system limitations;
- не использовать тон, который внушает больше уверенности, чем система заслуживает.

Для Smart MCP лучше стиль:

- спокойный;
- точный;
- технический;
- объясняющий;
- без ложной эмоциональной близости.

## 10.3. Источники и evidence

Если UI претендует на серьёзные решения, он должен показывать:

- citations;
- source links;
- artifact origin;
- policy reasons;
- direct quotes or evidence snippets там, где это возможно. [5]

Применительно к Smart MCP:

- cost estimate assumptions;
- security finding evidence;
- tool hidden reason;
- approval rationale;
- audit event references.

## 10.4. Appropriate friction

Не всё нужно делать frictionless. Microsoft прямо рекомендует добавлять friction в точках, где пользователь берёт на себя ответственность за output. [5]

Для Smart MCP это полезно на действиях:

- export / copy plan as final;
- create approval request;
- handoff to PR;
- mark finding as reviewed;
- reveal sensitive evidence.

---

## 11. Ошибки, пустые состояния и recovery UX

LLM chat without recovery path быстро теряет доверие.

### Обязательные error classes

- network / transport error;
- model timeout;
- tool error;
- policy denied;
- insufficient balance;
- expired capsule;
- unsupported file;
- partial evidence only.

### Что должен делать хороший UI

- показывать short human-readable reason;
- давать stable reason code для debugging;
- предлагать одно понятное next action;
- не терять user prompt;
- не терять last successful artifact.

Для Smart MCP, например:

- `expired_capsule` -> "Обновить capsule";
- `policy_denied` -> "Показать причину policy";
- `insufficient_balance` -> "Открыть Billing";
- `tool_not_in_capsule` -> "Перестроить capsule под текущую задачу".

---

## 12. Accessibility, responsive и interaction details

## 12.1. Accessibility

По источникам повторяются три вещи:

1. Чат не должен зависеть только от мыши. Нужны keyboard shortcuts и focus management. [8]
2. Voice input и multimodal input могут быть вопросом доступности, а не только convenience. [1][5][6]
3. Visual widgets должны иметь ясные text labels, а не только icon-only semantics. [2]

Минимальный baseline:

- visible focus rings;
- ARIA для custom controls;
- keyboard send / newline / retry / open details;
- screen-reader-friendly status announcements;
- достаточный contrast;
- text alternative для icon-only controls.

## 12.2. Responsive design

На desktop chat может жить рядом с details panel. На mobile это обычно приводит к перегрузке.

Лучше:

- на desktop: thread + right details/evidence panel;
- на tablet: collapsible evidence drawer;
- на mobile: thread first, details по sheet/drawer;
- не пытаться втиснуть широкие audit/cost tables внутрь узкого bubble.

## 12.3. Resize and density

NN/g отдельно подчёркивает пользу resize/maximize для chat surfaces с rich content. [1]

Для Smart MCP это особенно полезно, потому что Terraform, findings и policy evidence плохо читаются в маленьком popover-style chat.

---

## 13. Практики реализации на frontend

## 13.1. Предпочтительная модель состояния

Нужны три разных слоя state:

### Server state

- thread history;
- tool list;
- artifact detail;
- approval status;
- audit feed;
- billing summary.

Для этого подходит TanStack Query.

### Runtime / conversation state

- active thread;
- streaming message parts;
- tool call progress;
- attachments in composer;
- suggestions;
- per-message retry/edit state.

Для этого подходит runtime и Context API `assistant-ui`. [8][9]

### Local UI state

- open drawer/tab;
- expanded finding row;
- code block collapse state;
- resize state;
- selected evidence pane.

## 13.2. Message model

Хорошая реализация должна работать не только с `role=user|assistant`, а с richer part model:

- text part;
- tool invocation part;
- tool result part;
- citation/source part;
- attachment part;
- system badge/state part;
- approval part.

assistant-ui уже предполагает такую part-based модель. [9]

## 13.3. Streaming architecture

Рекомендуемый pattern:

1. Создать optimistic user message.
2. Создать assistant placeholder.
3. Стримить части ответа по chunks/parts.
4. Стримить tool states отдельно от текста.
5. Финализировать message status.
6. При ошибке оставлять уже полученный partial output, а не удалять всё.

## 13.4. Tool UI как component registry

Tool calls стоит маппить через registry:

- `planning.generate_architecture` -> `ArchitectureToolCard`
- `aws.read_inventory` -> `InventoryToolCard`
- `iac.generate_terraform` -> `TerraformToolCard`
- `security.review_plan` -> `SecurityReviewCard`
- `governance.create_approval` -> `ApprovalToolCard`

Это хорошо совпадает с `assistant-ui` tools API и generative UI. [8][9]

## 13.5. History and replay

Пользователь должен иметь возможность:

- вернуться в thread;
- найти связанный artifact;
- снова открыть approvals;
- сопоставить chat response и audit trail.

Значит, thread ID, capsule ID, artifact ID, approval ID и audit event IDs должны быть связаны на UI-модели, а не жить отдельными мирами.

## 13.6. Telemetry

У хорошего LLM chat UI есть собственная UX-аналитика:

- first prompt success rate;
- usage of prompt suggestions;
- attachment usage;
- retry/edit frequency;
- tool-card action CTR;
- approval creation rate;
- blocked-action rate;
- citation expansion rate;
- time-to-first-useful-result.

Без этого сложно понять, где интерфейс реально помогает, а где просто красиво выглядит.

---

## 14. Что это означает для Smart MCP

## 14.1. Правильный UX-паттерн для продукта

Для Smart MCP оптимален не "чат как главный экран", а модель:

```text
Assistant thread
  -> generates plan context
  -> reveals Tool Capsule
  -> renders structured artifacts
  -> opens evidence/action surfaces
  -> hands off to approvals/audit/billing/policies
```

То есть chat должен запускать и связывать workflow, а не поглощать весь control plane.

## 14.2. Что стоит сделать в MVP

### В thread

- clear intro copy про AWS-first, plan-only, no direct apply;
- 3–5 broad prompt starters;
- attachments;
- visible mode badges;
- structured run summary after first response.

### В structured tool UI

- selected tools;
- hidden tools with reasons;
- cost estimate card;
- security findings summary;
- approval request card;
- artifact availability card.

### В evidence surfaces

- Terraform tab;
- Cost tab;
- Security tab;
- Policy reasons drawer;
- Audit links.

### В recovery

- retry prompt;
- edit-and-resend;
- rebuild capsule action;
- open billing on entitlement error;
- open policy explanation on denied action.

## 14.3. Что лучше не делать в первой версии

- не строить слишком человечную assistant persona;
- не скрывать governance ограничения за дружелюбным copy;
- не перегружать thread длинными markdown reports, если данные можно отдать карточками и вкладками;
- не пытаться встроить весь dashboard внутрь conversation bubbles;
- не делать агрессивный autoscroll на streaming outputs.

---

## 15. Приоритетный checklist для Smart MCP UI

## Must

- [ ] Ясно показать текущий режим: plan-only / no direct apply.
- [ ] Дать broad prompt starters для first run.
- [ ] Поддержать attachments и prompt controls для scope/output.
- [ ] Показать Tool Capsule как отдельный structured объект.
- [ ] Показать hidden tools и policy reasons, а не просто скрывать их.
- [ ] Разделить text summary и detailed artifacts.
- [ ] Реализовать safe streaming без forced autoscroll-to-bottom.
- [ ] Добавить error states с recovery actions.
- [ ] Дать retry/edit flow для сообщений.
- [ ] Сохранить связку thread <-> artifact <-> approval <-> audit.

## Should

- [ ] Side-by-side artifact review panel.
- [ ] Inline suggestions after each major result.
- [ ] Save/share/export actions.
- [ ] Voice dictation для composer, если будет подтверждён use case.
- [ ] Citation/evidence expansion pattern.
- [ ] Message history и thread list.

## Could

- [ ] Side-by-side comparative mode для двух plans.
- [ ] Inline diff viewer for regenerated artifacts.
- [ ] Promptbook library для типовых infra scenarios.
- [ ] Persona-aware prompt starters by role.

---

## 16. Антипаттерны

1. **LLM chat как замена всему продукту.** [4][7]
2. **Пустой first screen без guidance.** [1][3]
3. **Suggested prompts текстом вместо кнопок.** [1][2]
4. **Необъяснённые ограничения и hidden capabilities.** [5][7]
5. **Autoscroll, который мешает читать streaming response.** [1]
6. **Сырые tool results в виде JSON/markdown blob вместо UI cards.** [7][8]
7. **Повтор текста модели и widget content.** [7]
8. **Слишком много inline complexity внутри маленького чата.** [7]
9. **Нет сохранения результата, хотя он имеет рабочую ценность.** [1]
10. **Нет явного recovery path после ошибок.**

---

## 17. Итог

Лучший LLM chat UI сегодня — это не "окно, куда можно писать". Это управляемый conversational workspace, где:

- chat собирает intent;
- prompt controls снижают неопределённость;
- structured UI показывает tools, artifacts и states;
- evidence подтверждает выводы;
- human controls удерживают доверие;
- история и side surfaces превращают ответ в рабочий результат.

Для Smart MCP это означает следующее: **assistant-ui стоит использовать как runtime и composable conversation layer, а не как финальный visual metaphor всего продукта**. Основной интерфейс должен строиться вокруг паттерна **chat + evidence + action**, где thread запускает workflow, а control plane surfaces делают этот workflow понятным, проверяемым и безопасным.

---

## 18. References

1. Nielsen Norman Group. "10 Guidelines for Designing Your Site’s AI Chatbots." 24 Apr 2026. https://www.nngroup.com/articles/ai-chatbots-design-guidelines/
2. Nielsen Norman Group. "Prompt Controls in GenAI Chatbots: 4 Main Uses and Best Practices." 2 Aug 2024. https://www.nngroup.com/articles/prompt-controls-genai/
3. Nielsen Norman Group. "New Users Need Support with Generative-AI Tools." 29 Mar 2024. https://www.nngroup.com/articles/new-ai-users-onboarding/
4. Nielsen Norman Group. "AI Chat Is Not (Always) the Answer." 1 Mar 2024. https://www.nngroup.com/articles/ai-chat-not-the-answer/
5. Microsoft Learn. "Creating a dynamic UX: guidance for generative AI applications." 16 Sep 2024. https://learn.microsoft.com/en-us/microsoft-cloud/dev/copilot/isv/ux-guidance
6. Microsoft Learn. "Principles of conversational experience design." updated 20 Jan 2026. https://learn.microsoft.com/en-us/microsoft-copilot-studio/guidance/cux-principles
7. Microsoft Learn. "User experience guidelines for MCP apps in declarative agents for Microsoft 365 Copilot." 6 Mar 2026. https://learn.microsoft.com/en-us/microsoft-365/copilot/extensibility/plugin-mcp-apps-ui-guidelines
8. assistant-ui. "README." accessed 28 May 2026. https://raw.githubusercontent.com/assistant-ui/assistant-ui/main/README.md
9. assistant-ui. "Assistant Context API." accessed 28 May 2026. https://raw.githubusercontent.com/assistant-ui/assistant-ui/main/apps/docs/content/docs/guides/context-api.mdx
