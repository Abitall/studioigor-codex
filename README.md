# StudioIgor для Codex Desktop

Порт [StudioIgor Skill](https://github.com/studioigor/studioigor-skill) для разработки игр в Codex. Автор оригинала — StudioIgor. Исходная версия порта привязана к коммиту `14d9d09b9a36371a9f038cfe02d882ff8b11dc19`. Лицензия — [MIT](LICENSE).

Навык ведёт проект от интервью и выбора движка до игровых тестовых сцен, вертикального среза и локальной сборки. Решения, результаты тестов и следующий шаг сохраняются в `.studioigor/`. Для Windows используйте PowerShell, Python 3.11+ и Git 2.31+. Node.js, браузер, Blender, движки и MCP подключаются по необходимости.

## Установка и запуск

Отправьте в Codex Desktop один промпт.

```text
Установи навык studioigor-codex из корня https://github.com/Abitall/studioigor-codex
в ~/.agents/skills/studioigor-codex. Если каталог уже существует, сообщи об этом.
```

Для ручной установки через Git запустите PowerShell.

```powershell
$skills = Join-Path ([Environment]::GetFolderPath('UserProfile')) '.agents/skills'
$target = Join-Path $skills 'studioigor-codex'
if (Test-Path -LiteralPath $target) { throw 'Каталог уже существует. Используйте процедуру обновления.' }
New-Item -ItemType Directory -Path $skills -Force | Out-Null
git clone https://github.com/Abitall/studioigor-codex.git $target
```

Также можно [скачать ZIP](https://github.com/Abitall/studioigor-codex/archive/refs/heads/main.zip). Распакуйте архив в `~/.agents/skills/studioigor-codex` так, чтобы `SKILL.md` лежал непосредственно в папке навыка.

После установки откройте новый чат Codex в папке будущей или существующей игры. [Документация OpenAI](https://learn.chatgpt.com/docs/build-skills)

```text
$studioigor-codex Помоги начать небольшую оригинальную браузерную игру.
Предложи варианты основного игрового цикла и задай один вопрос с рекомендацией.
```

## Проект и работа в команде

В чате можно попросить продолжить игру по `.studioigor/STATE.md`, провести плейтест или собрать вертикальный срез. Для ручного запуска из корня игры используйте команды ниже.

```powershell
$skill = Join-Path ([Environment]::GetFolderPath('UserProfile')) '.agents/skills/studioigor-codex'
python "$skill/scripts/studio.py" init . --name 'Моя игра'
python "$skill/scripts/studio.py" status --no-run
```

Роли создаются в `.codex/agents/` проекта. Для разработки несколькими агентами назначьте каждому отдельную ветку и Git worktree. Статус, решения и интеграцию ведёт главный агент. [Роли и worktrees](references/team.md)

Для справки по возможностям инструментов, настройке MCP и альтернативам см. [окружение](references/environment.md). Чтобы быстро проверить браузерный шаблон, запустите `python "$skill/assets/web-smoke/serve.py"` и откройте указанный локальный адрес. `node --test "$skill/assets/web-smoke/rules.test.mjs"` проверяет правила Relay Garden.

Проверка этапа контента пересчитывает объекты из `SCOPE.md`. Например, `count: glob: levels/*.json` считает файлы уровней. Та же проверка применяется к старым проектам с ручной отметкой `scope contract met`.

## Автопилот

Попросите Codex согласовать проект, цель, разрешённые изменения, тестовые команды, лимиты и локальные коммиты. После подтверждения основной режим использует локальную Automation Codex Desktop. При наличии CLI доступны одна итерация `tick` или ограниченная последовательность `run`.

Цели `slice`, `game` и `build` охватывают этапы до 7, 9 и 10 соответственно. Для полной игры и сборки автопилот заново проверяет объём контента. Для сборки он также проверяет файл результата для каждой обещанной платформы. Критерий произвольной цели задаётся через `--goal-test`.

Проверить состояние можно через `autopilot.py status` из корня игры. Для остановки используйте `autopilot.py stop` и приостановите расписание в Codex. Активный нативный ход можно отменить в Desktop. Итоги хранятся в `.studioigor/autopilot/REPORT.md`. Команды запуска и восстановления приведены в [справке автопилота](references/autopilot.md).

## Обновление и удаление

Для установки через Git обновите папку навыка командой `git -C "$target" pull --ff-only` с переменной `$target` из примера выше. Если навык установлен из ZIP или скопирован вручную, вынесите старую папку из `.agents/skills` как резервную копию и установите свежую. Сведения о проверках есть в [матрице совместимости](COMPATIBILITY.md).

Рабочие записи хранятся в папках игр, а общие предпочтения и индекс проектов — в `~/.studioigor-codex/user-choices`. Если вы задавали `STUDIOIGOR_UC`, сохраните данные из указанного там каталога.

Для удаления остановите активные запуски, отключите связанные расписания и вынесите или удалите ровно папку `~/.agents/skills/studioigor-codex`. Существующие игровые проекты можно продолжить вручную. Папку общих предпочтений удаляйте отдельно, если хотите сбросить их.

[Аудит оригинала](references/upstream-audit.md) · [Проверки и ограничения](COMPATIBILITY.md)
