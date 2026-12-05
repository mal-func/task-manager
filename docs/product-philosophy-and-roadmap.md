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

The model uses flexible nodes and typed relationships rather than rigid folders.

Suggested node types:
- Life area: a broad dimension of life (Research, Work, Health, Learning, Relationships, Music, Personal Projects).
- Pursuit/thread: an ongoing line of engagement that can be active, paused or dormant.
- Subject and topic: things someone wants to understand, including nested topics and chapters.
- Project and activity: things someone is building or doing.
- Action/task: a concrete next step.
- Resource: a book, paper, video, website, tool or other reference.
- Idea, person, place, event, artifact and moment: other useful memory objects.
- Thing: default unclassified capture.

Suggested hierarchy relationship: `part of` (child -> parent), with `contains` supported as its inverse representation. The UI should normalize both directions for navigation. Cross-connections retain typed relationships such as related to, prerequisite for, uses, explains, contradicts, inspired by, derived from, relevant to, references and continues.

A resource can relate to several subjects. An activity can connect to several topics and projects. A node should not be duplicated just because it appears in multiple contexts.

## Navigation and graph philosophy

Explore is progressive and hierarchical:
- **Overview:** only top-level life areas.
- **Area view:** threads, projects, subjects and major activities inside that area.
- **Nested views:** subjects/projects open to topics, chapters, tasks, resources and activities.
- **Connection inspection:** selecting a node reveals its parent path and all cross-connections, including those outside the current hierarchy.
- **Breadcrumbs:** users can return to any ancestor without losing their place.
- **Inbox:** unclassified captures remain accessible without appearing in the life-area overview.

The current map should show the direct children of the current hierarchy node, not all descendants. Search may find any node, but opening a result should reveal its hierarchy path. Connection inspection must not silently expand the hierarchy or clutter the current map.

The same underlying record can appear in multiple perspectives: Home as something to resume, Threads as an ongoing pursuit, Explore as a node in the knowledge graph, and Timeline as a historical event.

## Product surfaces

- **Home:** current context, active session, re-entry points, ongoing threads, recent memory and quick capture.
- **Explore:** hierarchical life-area and topic navigation, with a separate cross-connection inspection mode.
- **Threads:** ongoing pursuits and their accumulated context; status is independent of importance.
- **Timeline:** sessions, milestones and chronological history.
- **Inbox/Capture:** frictionless capture of thoughts, tasks, resources, links and ideas without deciding where they belong.

## Stages 1–5

| Stage | Build | Acceptance criteria |
|---|---|---|
| 1. Capture and threads | Flexible memory nodes, quick capture, editable items, threads, persistence, search and basic relationships. | A user can capture activities and ideas quickly, keep multiple pursuits, edit and connect items, and find them again. Unclassified captures are not forced into a hierarchy. |
| 2. Session history and contextual resumption | Complete per-thread session history, context-before, notes, next-step/re-entry point, active-session recovery and easy switching. | Returning after days or weeks restores the previous engagement context and provides an editable re-entry point. Session history remains chronological and is never overwritten. |
| 3. Connected knowledge | Life areas, subjects, topics, chapters, projects and resources; primary hierarchy plus many-to-many typed cross-links. | A user can navigate nested content without seeing the entire database, while resources and activities can connect across different areas and topics without duplication. |
| 4. Timeline and exploratory navigation | Chronological activity history, breadcrumbs, global search, node context, cross-connection inspection and useful navigation between perspectives. | Users can discover when and why something entered their life, follow links across areas, and return to a previous context without losing their place. |
| 5. Graph visualization and intelligent suggestions | Progressive graph visualization, filters and views, connection discovery, suggested links, summaries and resurfacing of dormant threads. | Graphs remain legible at scale; suggestions are explainable and optional; users can inspect, accept or dismiss them. Core memory remains usable without AI. |

## Technical constraints

- Retain the existing React/Vite frontend and FastAPI/SQLAlchemy/Alembic backend.
- Keep all data scoped to the authenticated user.
- Use the existing node/relationship model; do not introduce a rigid folder tree or duplicate records for multiple contexts.
- Make graph queries scoped and paginated as data grows. Avoid returning unbounded histories by default.
- Preserve existing data during migrations and test MySQL migration upgrade/downgrade.
- Treat navigation destinations as real product surfaces; hide or remove unfinished legacy routes rather than presenting dead links.
