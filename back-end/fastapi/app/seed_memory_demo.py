"""Seed a realistic PerOSna graph for one explicitly selected development user.

Run with SEED_MEMORY_DEMO_EMAIL=<existing-login-email>:
    python -m app.seed_memory_demo

This command is development-only, idempotent, and never deletes or rewrites user data.
"""
import asyncio
import os
from datetime import datetime, timedelta, timezone
from uuid import uuid4

from sqlalchemy import select

from app.config import settings
from app.database import SessionLocal
from app.models import MemoryNode, MemoryRelationship, MemorySession, User

DEMO_MARKER = "perosna-network-demo-v1"

# key, type, title, description, parent key, status
DEMO_NODES = [
    ("research", "life_area", "Research & Learning", "Questions, theories, papers and ongoing research pursuits.", None, "active"),
    ("software", "life_area", "Software & Building", "Products, engineering work and technical skills.", None, "active"),
    ("wellbeing", "life_area", "Health & Wellbeing", "Movement, recovery, nutrition and everyday routines.", None, "active"),
    ("culture", "life_area", "Culture & Leisure", "Music, books, games and things explored out of curiosity.", None, "active"),
    ("people", "life_area", "People & Community", "Relationships, conversations and shared plans.", None, "active"),

    ("emotion", "pursuit", "Emotion regulation", "Understand how people change, maintain and recover from emotional states.", "research", "active"),
    ("representation", "subject", "Mental representations", "How information is encoded, transformed and retrieved.", "research", "active"),
    ("memory", "subject", "Visual working memory", "Capacity, precision, maintenance and interference in visual memory.", "research", "active"),
    ("methods", "subject", "Research methods", "Experimental design, statistical inference and reproducible analysis.", "research", "active"),
    ("sota", "project", "SOTA reading map", "A structured reading trail across current theories and findings.", "research", "active"),
    ("reappraisal", "topic", "Cognitive reappraisal", "Changing the interpretation of a situation to alter its emotional impact.", "emotion", "active"),
    ("suppression", "topic", "Expressive suppression", "Response-focused regulation and its cognitive consequences.", "emotion", "active"),
    ("encoding", "topic", "Encoding formats", "Compare modality-specific and more abstract representational formats.", "representation", "active"),
    ("abstraction", "topic", "Abstraction & concepts", "How detailed perceptual information becomes stable conceptual knowledge.", "representation", "active"),
    ("ensemble", "topic", "Ensemble representations", "Summary statistics and representations of groups of objects.", "memory", "active"),
    ("interference", "topic", "Memory interference", "How concurrent tasks affect maintenance and retrieval.", "memory", "active"),
    ("bayes", "topic", "Bayesian analysis", "Model comparison, uncertainty and estimation.", "methods", "active"),
    ("experiment", "project", "Regulation task design", "Sketch paradigms and operationalize regulation strategies.", "emotion", "active"),
    ("papers", "resource", "Reading queue", "Papers and notes to revisit across research threads.", "sota", "active"),

    ("perosna", "project", "PerOSna", "A personal memory system for continuity across pursuits and life areas.", "software", "active"),
    ("cdis", "project", "CDIS template toolkit", "A reusable project scaffold and developer experience.", "software", "active"),
    ("backend", "subject", "Backend engineering", "APIs, persistence, authentication and data modeling.", "software", "active"),
    ("frontend", "subject", "Frontend engineering", "Interaction design, React state and polished interfaces.", "software", "active"),
    ("python", "subject", "Python", "Backend development, automation and analysis.", "software", "active"),
    ("typescript", "subject", "TypeScript", "Typed frontend architecture and maintainable application code.", "software", "active"),
    ("graph-ui", "task", "Interactive graph navigation", "Animate transitions between a node and its local network.", "perosna", "in_progress"),
    ("memory-api", "task", "Memory graph API", "Serve nodes, hierarchy, cross-links and session context.", "perosna", "done"),
    ("demo-data", "task", "Demo graph dataset", "Create realistic interconnected sample data for development.", "perosna", "in_progress"),
    ("ci", "topic", "CI and migrations", "Reliable tests, schema changes and deployment checks.", "cdis", "active"),
    ("fastapi", "topic", "FastAPI", "Async API routes, validation and dependency injection.", "backend", "active"),
    ("react", "topic", "React & state", "Component architecture, query caching and interaction state.", "frontend", "active"),
    ("sqlalchemy", "topic", "SQLAlchemy & Alembic", "ORM modeling and safe database migrations.", "backend", "active"),

    ("movement", "pursuit", "Movement routine", "Keep a sustainable mix of strength, mobility and outdoor activity.", "wellbeing", "active"),
    ("climbing", "activity", "Rock climbing", "Technique, problem solving and movement practice.", "movement", "active"),
    ("strength", "activity", "Strength training", "Progressive training with enough recovery.", "movement", "active"),
    ("nutrition", "subject", "Nutrition", "Simple meal planning and consistent energy.", "wellbeing", "active"),
    ("sleep", "topic", "Sleep routine", "Build a predictable wind-down and wake-up rhythm.", "wellbeing", "active"),
    ("walking", "activity", "Daily walks", "Low-friction movement and time away from screens.", "movement", "active"),

    ("music", "pursuit", "Music", "Listen closely, discover artists and keep a record of what resonates.", "culture", "active"),
    ("reading", "pursuit", "Reading", "Fiction and non-fiction worth returning to.", "culture", "active"),
    ("games", "pursuit", "Games & puzzles", "Play, learn and share small competitive challenges.", "culture", "active"),
    ("indie-rock", "topic", "Indie & alternative rock", "Guitar-driven music, distinctive production and exploratory songwriting.", "music", "active"),
    ("films", "topic", "Films", "Stories, visual language and filmmaking.", "culture", "active"),
    ("puzzles", "activity", "Word puzzles", "Connections, Wordle and other short-form puzzles.", "games", "active"),

    ("friends", "pursuit", "Friendships", "People to stay in touch with and shared experiences.", "people", "active"),
    ("meetups", "project", "Shared plans", "Ideas for meetups, outings and collaborative activities.", "people", "active"),
    ("conversations", "resource", "Conversation notes", "Small reminders and topics to pick up in future conversations.", "friends", "active"),
]

# Cross-links intentionally connect different branches of the hierarchy.
DEMO_LINKS = [
    ("emotion", "representation", "related to"),
    ("reappraisal", "memory", "relevant to"),
    ("suppression", "interference", "related to"),
    ("ensemble", "abstraction", "explains"),
    ("bayes", "experiment", "uses"),
    ("papers", "reappraisal", "references"),
    ("perosna", "representation", "inspired by"),
    ("perosna", "memory", "uses"),
    ("graph-ui", "react", "uses"),
    ("graph-ui", "memory-api", "uses"),
    ("demo-data", "sqlalchemy", "uses"),
    ("ci", "memory-api", "tests"),
    ("walking", "sleep", "relevant to"),
    ("music", "friends", "related to"),
    ("puzzles", "representation", "related to"),
    ("reading", "sota", "related to"),
    ("films", "emotion", "relevant to"),
]

DEMO_SESSIONS = [
    ("emotion", "Compare regulation strategies", "Review the distinction between antecedent- and response-focused strategies.", "Draft a comparison table for reappraisal and suppression."),
    ("representation", "Map representational formats", "Separate sensory format, abstract structure and retrieval demands.", "Add examples from visual and semantic memory."),
    ("perosna", "Design graph navigation", "The hierarchy should stay readable while cross-links remain discoverable.", "Test the transition from a life area into a node network."),
    ("graph-ui", "Prototype network interactions", "Explore radial placement and animated transitions.", "Check dense networks and mobile layout."),
    ("climbing", "Plan next climbing session", "Focus on foot placement and efficient movement.", "Choose a few technique drills."),
    ("reading", "Collect reading notes", "Keep short notes that make it easy to resume a book.", "Add the next chapter and one open question."),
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
            return "Demo memory already exists; no changes made."

        ids: dict[str, str] = {}
        now = datetime.now(timezone.utc).replace(tzinfo=None)
        for key, node_type, title, description, _parent, status in DEMO_NODES:
            node_id = str(uuid4())
            ids[key] = node_id
            db.add(MemoryNode(
                id=node_id, owner_id=user.id, node_type=node_type, title=title,
                description=description, properties={"demoDataset": DEMO_MARKER, "demoKey": key},
                status=status, created_at=now, updated_at=now - timedelta(days=(len(ids) * 2) % 31),
            ))
        await db.flush()

        for key, _node_type, _title, _description, parent, _status in DEMO_NODES:
            if parent:
                db.add(MemoryRelationship(
                    id=str(uuid4()), owner_id=user.id, source_node_id=ids[key],
                    target_node_id=ids[parent], relationship_type="part of", properties={"demo": True},
                ))
        for source, target, relation in DEMO_LINKS:
            db.add(MemoryRelationship(
                id=str(uuid4()), owner_id=user.id, source_node_id=ids[source],
                target_node_id=ids[target], relationship_type=relation, properties={"demo": True},
            ))
        for index, (key, title, context, next_step) in enumerate(DEMO_SESSIONS):
            started = now - timedelta(days=index * 3 + 1)
            db.add(MemorySession(
                id=str(uuid4()), owner_id=user.id, node_id=ids[key], title=title,
                started_at=started, ended_at=started + timedelta(minutes=35 + index * 5),
                context_before=context, notes=f"Demo session notes for {title.lower()}.",
                next_step=next_step, created_at=started,
            ))
        await db.commit()
        return f"Seeded {len(DEMO_NODES)} nodes, {len(DEMO_LINKS) + len([n for n in DEMO_NODES if n[4]])} relationships and {len(DEMO_SESSIONS)} sessions for {email}."


async def main() -> None:
    print(await seed_memory_demo())


if __name__ == "__main__":
    asyncio.run(main())
