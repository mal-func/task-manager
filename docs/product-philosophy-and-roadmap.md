# PerOSna: Product philosophy and implementation roadmap

## Product purpose

PerOSna is an external memory and continuity system for a curious, multi-interest person. It remembers pursuits, activities, knowledge, ideas, context and relationships so that a person can move between interests and return later without reconstructing everything from memory.

The objective is not to minimize the number of active pursuits or maximize task completion. It is to reduce the cognitive cost of switching between pursuits and resuming them.

## Core principles

1. **Continuity over focus.** Many pursuits can remain active, paused, dormant or revisited. Unfinished does not mean failed.
2. **Activities and knowledge belong together.** The system remembers what someone did, what they learned, what they were thinking, what they discovered and what they intended to do next.
3. **Capture before classification.** Quick capture must be nearly frictionless. Unclassified items go to an Inbox and never clutter the top-level map.
4. **A graph underneath, multiple useful views above it.** The graph is the underlying data model, not a mandatory interface or one giant visualization.
5. **Hierarchy and relationships are distinct.** A node has at most one primary place in the navigable hierarchy, but can have many cross-connections to nodes in other areas, subjects or projects.
6. **Contextual resumption.** Reopening a thread should restore where the person left off, what they were doing, relevant notes and the next re-entry point.
7. **No AI dependency for core operation.** Capture, search, persistence, editing, linking and resumption must work without AI. AI can later summarize, suggest and reconstruct context.
8. **Low maintenance overhead.** The system should reduce remembering and organizing work, not become another organizational hobby.

## Information model

PerOSna has three primary navigation levels:

1. **Life area:** a broad dimension of life such as Research, Software, Health, Leisure or Relationships.
2. **Subject / pursuit:** an ongoing area of engagement such as Automaticity, Guitar, Running, Python or Reading.
3. **Activity:** a bounded, trackable thing someone did, is doing or plans to do, such as reviewing a paper, practising guitar, going for a run or implementing a feature.

Activities may be attached directly to a life area when a subject would be artificial or unnecessary. Subjects are not restricted to academic knowledge; they can represent hobbies, skills, routines and ongoing pursuits.

Tasks are optional smaller actions within an activity, not a mandatory fourth navigation layer. Some activities need a checklist; others (a run, a reading session or a social event) are naturally atomic. Sessions are dated occurrences of work on an activity and are the source of elapsed-time totals.

The existing flexible node and typed-relationship model remains the persistence foundation. Use node types `life_area`, `subject`, `activity`, `task`, `resource` and flexible custom types. Activity-specific fields live in structured properties initially, with common fields for category, status, notes, checkpoint, next step, money/resources and timestamps. Category-specific forms can add fields for reading/research, exercise, learning, development, social events and other activity types.

Suggested hierarchy relationship: `part of` (child -> parent), with `contains` supported as its inverse. Each node has at most one primary hierarchical parent. Cross-connections are independent typed relationships: related to, prerequisite for, uses, explains, contradicts, inspired by, derived from, relevant to, references and continues. Activities and resources can connect across subjects and life areas without duplication.

## Navigation and graph philosophy

- The life-area overview is a concise list with activity counts, subject counts, session counts, time invested and recent activity.
- Opening a life area reveals its subjects and direct activities.
- Opening a subject reveals its activities, with timeline/list as the default and network as an alternate view.
- Selecting an activity opens its detail record. This is the terminal navigation surface, not another graph.
- Activity details hold notes, checkpoints, tasks, sessions, time totals, resources/attachments, expenses and cross-connections.
- A subject or activity can be inspected through chronological and network perspectives. Chronology is the default because all activities share time even when semantic relationships are sparse.
- Network mode supports pan, zoom, node focus, hover summaries and cross-links. The graph is a view of the data, not the data structure itself.
- Unclassified captures remain in Inbox and do not clutter life-area views.

The same record can appear in Home, Explore, Activities and Timeline. Changing views must not duplicate or mutate the underlying object.

## Product surfaces

- **Home:** life-area summaries, current sessions, recent activities and quick capture.
- **Explore:** life areas, subjects, subject timelines and interactive network mode.
- **Activities:** searchable, filterable activity history and terminal activity detail pages.
- **Timeline:** chronological history across all life areas.
- **Inbox/Capture:** quick capture before classification.
- **Resources:** a later dedicated view of files, links and references; resources remain linkable from subjects and activities.

## Stages 1–5

| Stage | Build | Acceptance criteria |
|---|---|---|
| 1. Capture and activity records | Life areas, subjects, activities, flexible activity metadata and quick capture. | A user can record a run, reading session, research task or coding activity without inventing extra hierarchy. |
| 2. Activity history and resumption | Sessions, time tracking, notes, checkpoints, next steps and optional subtasks. | Returning to an activity restores its history and clear re-entry point. |
| 3. Connected knowledge | Typed cross-links, resources, prerequisites and relationships across life areas. | Users can connect activities and resources without duplicating records. |
| 4. Timeline and navigation | Global activity timeline, subject timelines, filters, search and useful life-area summaries. | Users can understand what they did and when, across otherwise unrelated pursuits. |
| 5. Interactive graph and intelligent suggestions | Zoomable graph, clustering, progressive detail, hover summaries and optional link suggestions. | Large networks remain navigable; chronology remains the default and AI is not required for core use. |

## Technical constraints

- Retain the existing React/Vite frontend and FastAPI/SQLAlchemy/Alembic backend.
- Keep all data scoped to the authenticated user.
- Use the existing node/relationship model; do not introduce a rigid folder tree or duplicate records for multiple contexts.
- Make graph queries scoped and paginated as data grows. Avoid returning unbounded histories by default.
- Preserve existing data during migrations and test MySQL migration upgrade/downgrade.
- Treat navigation destinations as real product surfaces; hide or remove unfinished legacy routes rather than presenting dead links.
