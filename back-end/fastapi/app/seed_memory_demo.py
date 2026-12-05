"""Seed a year of activity-centred sample data for a selected development user.

Run with NODE_ENV=development and SEED_MEMORY_DEMO_EMAIL=<existing-login-email>.
The seed is idempotent and never deletes or rewrites user data.
"""
import asyncio
import os
from datetime import datetime, timedelta, timezone
from uuid import uuid4

from sqlalchemy import select

from app.config import settings
from app.database import SessionLocal
from app.models import MemoryNode, MemoryRelationship, MemorySession, User

DEMO_MARKER = "perosna-year-demo-v2"

# key, type, title, description, parent key, status
DEMO_NODES = [
    ("research", "life_area", "Research & Learning", "Research questions, papers, theories and learning.", None, "active"),
    ("software", "life_area", "Software & Building", "Engineering projects and technical skills.", None, "active"),
    ("health", "life_area", "Health & Wellbeing", "Exercise, routines and recovery.", None, "active"),
    ("leisure", "life_area", "Culture & Leisure", "Music, books, games and creative interests.", None, "active"),
    ("social", "life_area", "People & Community", "Friendships, events and shared plans.", None, "active"),
    ("automaticity", "subject", "Automaticity", "Skill acquisition, practice and automatic processing.", "research", "active"),
    ("emotion", "subject", "Emotion regulation", "How people change, maintain and recover from emotional states.", "research", "active"),
    ("representations", "subject", "Mental representations", "How information is encoded, transformed and retrieved.", "research", "active"),
    ("methods", "subject", "Research methods", "Experimental design, statistics and reproducible analysis.", "research", "active"),
    ("perosna", "subject", "PerOSna", "A personal memory system for activity tracking and continuity.", "software", "active"),
    ("cdis", "subject", "CDIS toolkit", "Reusable project templates and developer tooling.", "software", "active"),
    ("python", "subject", "Python", "Programming, automation and analysis.", "software", "active"),
    ("running", "subject", "Running", "Build consistency, endurance and aerobic fitness.", "health", "active"),
    ("strength", "subject", "Strength training", "Progressive resistance training and recovery.", "health", "active"),
    ("guitar", "subject", "Guitar", "Technique, songs and deliberate practice.", "leisure", "active"),
    ("reading", "subject", "Reading", "Fiction and non-fiction reading.", "leisure", "active"),
    ("music", "subject", "Music discovery", "Albums, artists and listening notes.", "leisure", "active"),
    ("friendships", "subject", "Friendships", "Staying in touch and shared experiences.", "social", "active"),
]

# Activities are bounded records. Their category-specific fields live in properties.
ACTIVITY_SEEDS = [
    ("actr", "Review the ACT-R paper", "automaticity", "reading", "Understand ACT-R's account of skill acquisition.", ["ACT-R paper.pdf", "https://act-r.psy.cmu.edu/"], 0, "Compare production-rule learning with instance theory."),
    ("logan", "Read Logan's Instance Theory", "automaticity", "reading", "Study instance retrieval and automaticity.", ["Logan - Instance Theory.pdf"], 0, "Compare assumptions with ACT-R."),
    ("compare-theories", "Compare ACT-R and Instance Theory", "automaticity", "research", "Identify explanatory differences between the two accounts.", ["ACT-R paper.pdf", "Logan - Instance Theory.pdf"], 0, "Write a short synthesis."),
    ("typing-pilot", "Review typing-task pilot data", "automaticity", "research", "Inspect response times and interference effects.", ["pilot-data.csv", "analysis-notebook.ipynb"], 0, "Check exclusions and moving-window choices."),
    ("emotion-review", "Read emotion regulation overview", "emotion", "reading", "Build a conceptual map of regulation strategies.", ["Emotion regulation review.pdf"], 0, "Separate antecedent- and response-focused strategies."),
    ("reappraisal", "Summarise cognitive reappraisal", "emotion", "research", "Record core mechanisms and open questions.", ["Reappraisal notes.md"], 0, "Compare with expressive suppression."),
    ("encoding", "Map representational formats", "representations", "research", "Distinguish modality-specific and abstract formats.", ["Representation notes.md"], 0, "Collect examples from visual memory."),
    ("stats", "Work through mixed-effects models", "methods", "learning", "Understand fixed effects, random effects and model comparison.", ["Mixed models chapter.pdf"], 0, "Fit a model to a toy dataset."),
    ("graph-design", "Design activity-centred navigation", "perosna", "development", "Define the life area, subject and activity navigation model.", ["Product notes.md"], 0, "Validate with a year of sample data."),
    ("graph-build", "Implement zoomable memory graph", "perosna", "development", "Build pan, zoom, node focus and relationship display.", ["Graph prototype"], 0, "Test dense graphs and keyboard navigation."),
    ("activity-forms", "Build category-specific activity forms", "perosna", "development", "Support reading, exercise, learning and development records.", ["Activity schema notes.md"], 0, "Add custom activity types."),
    ("cdis-release", "Publish CDIS template toolkit", "cdis", "development", "Prepare package, validate scaffold and publish release.", ["npm package"], 0, "Collect feedback and plan next release."),
    ("python-practice", "Complete Python practice set", "python", "learning", "Practice data structures and small automation tasks.", ["Practice repository"], 0, "Review weak areas."),
    ("easy-run", "Easy outdoor run", "running", "exercise", "Low-intensity aerobic run.", ["Running route"], 0, "Keep conversational pace."),
    ("interval-run", "Interval running session", "running", "exercise", "Short interval session with warm-up and cooldown.", ["Training plan"], 0, "Review effort and recovery."),
    ("strength-session", "Strength training session", "strength", "exercise", "Full-body strength training.", ["Training log"], 0, "Progress load only if technique is stable."),
    ("guitar-practice", "Guitar technique practice", "guitar", "learning", "Chord transitions, rhythm and clean fretting.", ["Practice playlist"], 0, "Repeat difficult transitions slowly."),
    ("book-session", "Read a book chapter", "reading", "reading", "Read and capture a few notes.", ["Book notes"], 0, "Continue with the next chapter."),
    ("album-listen", "Listen to an album attentively", "music", "creative", "Listen without multitasking and note standout tracks.", ["Album listening notes"], 0, "Explore related artists."),
    ("friend-meetup", "Meet a friend", "friendships", "social", "Catch up and make time for shared activities.", [], 0, "Follow up on plans."),
]

DEMO_LINKS = [
    ("automaticity", "representations", "related to"),
    ("emotion", "representations", "relevant to"),
    ("compare-theories", "actr", "prerequisite for"),
    ("compare-theories", "logan", "prerequisite for"),
    ("typing-pilot", "methods", "uses"),
    ("graph-design", "automaticity", "inspired by"),
    ("graph-build", "graph-design", "continues"),
    ("easy-run", "strength", "related to"),
    ("guitar-practice", "music", "relevant to"),
    ("book-session", "automaticity", "related to"),
]

# Repeated practice sessions distributed through the year; activity IDs map to ACTIVITY_SEEDS.
SESSION_PATTERNS = [
    ("actr", 8, 55, "Read and annotated sections; captured questions about production rules.", "Compare with instance retrieval."),
    ("logan", 6, 48, "Worked through the theory and examples.", "Write a concise account of the model."),
    ("compare-theories", 5, 65, "Compared assumptions and explanatory targets.", "Refine the comparison table."),
    ("typing-pilot", 7, 75, "Checked data quality and response-time patterns.", "Inspect interference contrasts."),
    ("emotion-review", 8, 50, "Collected definitions and distinctions between strategies.", "Map candidate mechanisms."),
    ("reappraisal", 5, 45, "Summarised reappraisal mechanisms.", "Compare with suppression."),
    ("encoding", 6, 60, "Organised examples by representational format.", "Add evidence from visual memory."),
    ("stats", 8, 70, "Worked through model specification and interpretation.", "Fit the example model."),
    ("graph-design", 7, 80, "Refined the navigation model and activity hierarchy.", "Review interaction edge cases."),
    ("graph-build", 10, 95, "Implemented and tested graph interaction behaviour.", "Test larger datasets."),
    ("activity-forms", 6, 65, "Defined common and category-specific fields.", "Add attachment handling."),
    ("cdis-release", 6, 90, "Validated package scaffolding and release workflow.", "Gather user feedback."),
    ("python-practice", 18, 35, "Completed a focused coding practice block.", "Review mistakes and retry."),
    ("easy-run", 24, 32, "Completed an easy aerobic run.", "Keep a steady weekly routine."),
    ("interval-run", 10, 42, "Completed intervals with warm-up and cooldown.", "Adjust effort based on recovery."),
    ("strength-session", 30, 50, "Completed strength work and recorded progress.", "Recover before the next session."),
    ("guitar-practice", 28, 25, "Practised chord changes and rhythm.", "Repeat the difficult transition."),
    ("book-session", 20, 30, "Read a chapter and captured a short note.", "Continue reading."),
    ("album-listen", 14, 42, "Listened attentively and noted favourite tracks.", "Explore an adjacent artist."),
    ("friend-meetup", 8, 110, "Spent time catching up and making plans.", "Send a follow-up message."),
]


async def seed_memory_demo() -> str:
    if settings.node_env != "development":
        raise RuntimeError("Demo memory seeding is allowed only when NODE_ENV=development.")
    email = os.getenv("SEED_MEMORY_DEMO_EMAIL", "").strip().lower()
    if not email:
        raise RuntimeError("Set SEED_MEMORY_DEMO_EMAIL to an existing user's login email.")
    async with SessionLocal() as db:
        user = await db.scalar(select(User).where(User.email == email, User.deleted_at.is_(None)))
        if user is None:
            raise RuntimeError(f"No active user found for {email}. Create the account first.")
        existing = await db.scalar(select(MemoryNode.id).where(
            MemoryNode.owner_id == user.id,
            MemoryNode.properties["demoDataset"].as_string() == DEMO_MARKER,
        ).limit(1))
        if existing:
            return "Year demo already exists; no changes made."
        ids: dict[str, str] = {}
        now = datetime.now(timezone.utc).replace(tzinfo=None)
        for key, node_type, title, description, _parent, state in DEMO_NODES:
            node_id = str(uuid4())
            ids[key] = node_id
            db.add(MemoryNode(id=node_id, owner_id=user.id, node_type=node_type, title=title,
                description=description, properties={"demoDataset": DEMO_MARKER, "demoKey": key},
                status=state, created_at=now, updated_at=now))
        for activity_index, (key, title, parent, category, description, resources, money_spent, checkpoint) in enumerate(ACTIVITY_SEEDS):
            node_id = str(uuid4())
            ids[key] = node_id
            db.add(MemoryNode(id=node_id, owner_id=user.id, node_type="activity", title=title,
                description=description, properties={"demoDataset": DEMO_MARKER, "demoKey": key,
                    "category": category, "status": "completed" if key not in {"graph-build", "activity-forms", "interval-run"} else "in_progress",
                    "notes": f"Demo notes: {description}", "checkpoint": checkpoint,
                    "nextStep": "Return to the checkpoint and continue with the next concrete step.",
                    "moneySpent": money_spent, "resources": "\n".join(resources),
                    "occurredAt": (now - timedelta(days=(activity_index * 17) % 340)).isoformat()},
                status="completed", created_at=now, updated_at=now))
        await db.flush()
        for key, _typ, _title, _desc, parent, _state in DEMO_NODES:
            if parent:
                db.add(MemoryRelationship(id=str(uuid4()), owner_id=user.id,
                    source_node_id=ids[key], target_node_id=ids[parent],
                    relationship_type="part of", properties={"demo": True}))
        for key, _title, parent, _category, _desc, _resources, _money, _checkpoint in ACTIVITY_SEEDS:
            db.add(MemoryRelationship(id=str(uuid4()), owner_id=user.id,
                source_node_id=ids[key], target_node_id=ids[parent],
                relationship_type="part of", properties={"demo": True}))
        for source, target, relation in DEMO_LINKS:
            db.add(MemoryRelationship(id=str(uuid4()), owner_id=user.id,
                source_node_id=ids[source], target_node_id=ids[target],
                relationship_type=relation, properties={"demo": True}))
        # Build a full-year sequence of sessions, with varied weekdays and gaps.
        session_count = 0
        for activity_key, count, base_minutes, note, next_step in SESSION_PATTERNS:
            for index in range(count):
                day_offset = (index * 13 + (sum(ord(c) for c in activity_key) % 23)) % 340
                started = now - timedelta(days=day_offset, hours=(index * 3) % 12)
                length = base_minutes + ((index * 17) % 31) - 10
                db.add(MemorySession(id=str(uuid4()), owner_id=user.id, node_id=ids[activity_key],
                    title=next(title for key, title, *_ in ACTIVITY_SEEDS if key == activity_key),
                    started_at=started, ended_at=started + timedelta(minutes=max(10, length)),
                    context_before="Resume from the previous checkpoint.",
                    notes=note, next_step=next_step, created_at=started))
                session_count += 1
        # A small set of optional task records demonstrates subtasks without imposing a task layer.
        task_specs = [
            ("actr-task-1", "Annotate the learning mechanism", "actr"),
            ("actr-task-2", "Write three open questions", "actr"),
            ("run-task-1", "Warm up and cool down", "easy-run"),
            ("guitar-task-1", "Practise chord transitions", "guitar-practice"),
            ("perosna-task-1", "Test graph panning and zoom", "graph-build"),
        ]
        for key, title, parent in task_specs:
            db.add(MemoryNode(id=ids.setdefault(key, str(uuid4())), owner_id=user.id,
                node_type="task", title=title, description="Optional subtask within an activity.",
                properties={"demoDataset": DEMO_MARKER, "demoKey": key, "status": "completed"},
                status="completed", created_at=now, updated_at=now))
            db.add(MemoryRelationship(id=str(uuid4()), owner_id=user.id,
                source_node_id=ids[key], target_node_id=ids[parent],
                relationship_type="part of", properties={"demo": True}))
        await db.commit()
        return f"Seeded {len(DEMO_NODES)} life-area/subject nodes, {len(ACTIVITY_SEEDS)} activities, {len(task_specs)} optional tasks, {session_count} sessions and {len(DEMO_LINKS)} cross-links for {email}."


async def main() -> None:
    print(await seed_memory_demo())


if __name__ == "__main__":
    asyncio.run(main())
