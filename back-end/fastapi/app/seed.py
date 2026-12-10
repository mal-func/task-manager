"""Idempotently seed perOSn roles, an optional admin and local demo records."""
import asyncio, os
from datetime import datetime, timedelta, timezone
import hashlib
from zoneinfo import ZoneInfo
from uuid import NAMESPACE_URL, uuid4, uuid5
from sqlalchemy import delete, select
from app.database import SessionLocal
from app.models import DemoChartDataset, DemoChartPoint, DemoStateMetric, DemoTableDataset, DemoTableRow, MemoryNode, MemoryRelationship, MemorySession, Permission, Role, User, user_roles
from app.domains.events.models import DomainEvent
from app.domains.planning.models import PlanningSchedule
from app.domains.recurrence.models import RecurrenceRule
from app.domains.tracking.models import TrackingSegment, TrackingSessionState, UserTrackingState
from app.security import hash_password
ROLE_PERMISSIONS = {"admin":["users:read","users:write","roles:manage"],"manager":["users:read"],"user":[]}
STATES = [("Mizoram","15"),("Tamil Nadu","33"),("Madhya Pradesh","23"),("Maharashtra","27"),("Chhattisgarh","22"),("Gujarat","24"),("Odisha","21"),("Andhra Pradesh","37"),("Karnataka","29"),("Goa","30"),("Kerala","32"),("Telangana","36"),("West Bengal","19"),("Puducherry","34"),("Arunachal Pradesh","12"),("Assam","18"),("Nagaland","13"),("Meghalaya","17"),("Manipur","14"),("Tripura","16"),("Uttar Pradesh","09"),("Rajasthan","08"),("Delhi","07"),("Haryana","06"),("Sikkim","11"),("Bihar","10"),("Jharkhand","20"),("Ladakh","38"),("Jammu and Kashmir","01"),("Himachal Pradesh","02"),("Punjab","03"),("Uttarakhand","05"),("Chandigarh","04"),("Lakshadweep","31"),("Andaman and Nicobar Islands","35"),("Dadra and Nagar Haveli and Daman and Diu","26")]
MONTHS = ["Jan","Feb","Mar","Apr","May","Jun"]
CHARTS = [
("monthly-revenue","Monthly Revenue","bar","Single-series bar chart — revenue per month.",[(m,None,20000+i*9300) for i,m in enumerate(MONTHS)]),
("quarterly-sales-by-region","Quarterly Sales by Region","bar","Grouped bar chart — multiple series sharing the same labels.",[(q,r,5000+(i*4211)%35000) for i,q in enumerate(["Q1","Q2","Q3","Q4"]) for r in ["North","South","East","West"]]),
("website-traffic","Website Traffic","line","Single-series line chart — daily visits.",[(d,None,800+i*570) for i,d in enumerate(["Mon","Tue","Wed","Thu","Fri","Sat","Sun"])]),
("revenue-vs-cost","Revenue vs. Cost","line","Multi-series line chart — two series sharing the same labels.",[(m,s,v) for i,m in enumerate(MONTHS) for s,v in [("Revenue",30000+i*8000),("Cost",15000+i*4500)]]),
("user-growth","User Growth","area","Area chart — cumulative users over time.",[(m,None,300+i*420) for i,m in enumerate(MONTHS)]),
("market-share","Market Share","pie","Pie chart — share of total by category.",[(n,None,10+i*6) for i,n in enumerate(["Product A","Product B","Product C","Product D","Other"])]),
("budget-allocation","Budget Allocation","donut","Donut chart — share of total budget by department.",[(n,None,12+i*4) for i,n in enumerate(["Engineering","Marketing","Sales","Operations","Support"])]),
("team-performance","Team Performance","radial","Radial chart — percentage completion per team.",[(n,None,55+i*10) for i,n in enumerate(["Frontend","Backend","QA","DevOps"])])]
def table_rows(slug):
    if slug == "orders": return [{"orderId":f"ORD-{1000+i}","customer":f"Customer {i+1}","amount":500+i*537,"status":["Pending","Shipped","Delivered","Cancelled"][i%4],"placedOn":f"2026-{i%9+1:02d}-{i%27+1:02d}"} for i in range(24)]
    if slug == "employees": return [{"name":f"Employee {i+1}","department":["Engineering","Marketing","Sales","Support","Operations"][i%5],"email":f"employee{i+1}@example.com","isActive":i%7 != 0} for i in range(18)]
    return [{"name":f"Product {i+1}","category":["Electronics","Apparel","Home & Kitchen","Sports","Books"][i%5],"price":199+i*1200,"stock":i*23%501,"rating":round(3+(i%20)/10,1)} for i in range(20)]
def demo_id(key: str) -> str:
    return str(uuid5(NAMESPACE_URL, f"perosna-local-demo:{key}"))


async def seed_perosn_workspace(db, user: User):
    """Create an idempotent, realistic perOSn workspace for the local demo account."""
    now = datetime.now(timezone.utc)
    zone = "Asia/Kolkata"
    today = now.astimezone(ZoneInfo(zone)).date()
    node_specs = [
        ("learning", "life_area", "Learning & Research", "Reading, study and building skills."),
        ("health", "life_area", "Health & Movement", "Exercise, sports and recovery."),
        ("personal", "life_area", "Personal & Leisure", "Outings, rest and recreation."),
        ("reading", "activity", "Reading", "Books, papers and long-form reading.", "learning"),
        ("study", "activity", "Study", "Structured learning and revision.", "learning"),
        ("coding", "activity", "Coding", "Software projects and programming practice.", "learning"),
        ("gym", "activity", "Gym", "Strength and conditioning.", "health"),
        ("sports", "activity", "Sports", "Recreational and competitive sports.", "health"),
        ("sleeping", "activity", "Sleeping", "Sleep routine and recovery.", "health"),
        ("outing", "activity", "Outing", "Going out and exploring places.", "personal"),
        ("chillout", "activity", "Chillout", "Unstructured downtime and leisure.", "personal"),
        ("read-paper", "task", "Read a research paper", "Read one paper and record its central claim.", "reading"),
        ("review-notes", "task", "Review study notes", "Review and consolidate the week's notes.", "study"),
        ("build-feature", "task", "Build a small app feature", "Implement and test one focused feature.", "coding"),
        ("strength-session", "task", "Strength training session", "Complete a planned gym session.", "gym"),
        ("evening-walk", "task", "Evening walk", "Take a relaxed walk outdoors.", "sports"),
        ("weekend-outing", "task", "Plan a weekend outing", "Choose a place and make a simple plan.", "outing"),
        ("music-leisure", "task", "Music and gaming break", "Make time for music or a game.", "chillout"),
    ]
    nodes = {}
    parents = {}
    for spec in node_specs:
        key, node_type, title, description, *parent_key = spec
        node_id = demo_id(f"node:{key}")
        node = await db.get(MemoryNode, node_id)
        if node is None:
            node = MemoryNode(
                id=node_id, owner_id=user.id, node_type=node_type, title=title,
                description=description, properties={"demo": True}, status="active",
            )
            db.add(node)
        else:
            node.node_type, node.title, node.description = node_type, title, description
            node.properties, node.status = {"demo": True}, "active"
        nodes[key] = node
        if parent_key:
            parents[key] = parent_key[0]

    # Persist referenced nodes before inserting relationships, sessions or events.
    await db.flush()

    for child_key, parent_key in parents.items():
        edge_id = demo_id(f"edge:{child_key}:{parent_key}")
        edge = await db.get(MemoryRelationship, edge_id)
        if edge is None:
            db.add(MemoryRelationship(
                id=edge_id, owner_id=user.id,
                source_node_id=nodes[child_key].id, target_node_id=nodes[parent_key].id,
                relationship_type="part of", properties={"demo": True},
            ))
    await db.flush()

    # Seed a small completed history so the actual timeline and activity summaries
    # are populated without leaving any timer running in the demo account.
    history = [
        ("read-paper", "Read a research paper", 2, 45),
        ("strength-session", "Strength training session", 1, 55),
        ("build-feature", "Build a small app feature", 0, 35),
    ]
    first_start = None
    for index, (node_key, title, days_ago, minutes) in enumerate(history):
        started = now - timedelta(days=days_ago, hours=2 + index, minutes=minutes)
        ended = started + timedelta(minutes=minutes)
        first_start = started if first_start is None else min(first_start, started)
        session_id = demo_id(f"session:{node_key}")
        session = await db.get(MemorySession, session_id)
        if session is None:
            session = MemorySession(
                id=session_id, owner_id=user.id, node_id=nodes[node_key].id,
                title=title, started_at=started, ended_at=ended,
                timer_state="completed", state_started_at=None,
                accumulated_seconds=minutes * 60, break_seconds=0,
            )
            db.add(session)
            await db.flush()
        projection = await db.get(TrackingSessionState, session_id)
        if projection is None:
            db.add(TrackingSessionState(
                session_id=session_id, owner_id=user.id, status="completed",
                current_state_since=None, focus_group_id=None,
                persistent_background=False, revision=1,
            ))
        segment_id = demo_id(f"segment:{node_key}")
        segment = await db.get(TrackingSegment, segment_id)
        if segment is None:
            db.add(TrackingSegment(
                id=segment_id, owner_id=user.id, session_id=session_id,
                mode="focus", started_at=started, ended_at=ended,
            ))
        for event_type, event_time in (("session_started", started), ("session_completed", ended)):
            event_id = demo_id(f"event:{node_key}:{event_type}")
            if await db.get(DomainEvent, event_id) is None:
                db.add(DomainEvent(
                    id=event_id, owner_id=user.id, event_type=event_type,
                    entity_type="session", entity_id=session_id, node_id=nodes[node_key].id,
                    session_id=session_id, occurred_at=event_time,
                    metadata_json={"demo": True, "mode": "focus", "nodeTitle": title},
                    idempotency_key=f"perosna-demo:{node_key}:{event_type}",
                ))

    tracking = await db.get(UserTrackingState, user.id)
    if tracking is None:
        db.add(UserTrackingState(
            user_id=user.id, tracking_started_at=first_start,
            current_focus_group_id=None, revision=0,
        ))

    # Upcoming planned work makes the planning/calendar views immediately useful.
    tomorrow = now + timedelta(days=1)
    local_start = tomorrow.astimezone(ZoneInfo(zone)).replace(
        hour=18, minute=0, second=0, microsecond=0
    )
    start_utc = local_start.astimezone(timezone.utc)
    plans = [
        ("study-period", nodes["study"].id, "period", {
            "planned_start_date": today, "planned_end_date": today + timedelta(days=7),
        }, None),
        ("paper-reading-block", nodes["read-paper"].id, "time_block", {
            "planned_start_at": start_utc, "planned_end_at": start_utc + timedelta(minutes=60),
        }, 3600),
        ("feature-deadline", nodes["build-feature"].id, "deadline", {
            "deadline_at": now + timedelta(days=7),
        }, None),
    ]
    for key, node_id, kind, fields, target_seconds in plans:
        schedule_id = demo_id(f"schedule:{key}")
        schedule = await db.get(PlanningSchedule, schedule_id)
        if schedule is None:
            db.add(PlanningSchedule(
                id=schedule_id, owner_id=user.id, node_id=node_id,
                schedule_kind=kind, timezone=zone, status="active",
                target_duration_seconds=target_seconds,
                idempotency_key=f"perosna-demo:{key}",
                request_hash=hashlib.sha256(f"perosna-demo:{key}".encode()).hexdigest(), **fields,
            ))

    recurrence_id = demo_id("recurrence:review-notes")
    recurrence = await db.get(RecurrenceRule, recurrence_id)
    if recurrence is None:
        db.add(RecurrenceRule(
            id=recurrence_id, owner_id=user.id, node_id=nodes["review-notes"].id,
            frequency="weekly", interval=1, by_weekday=[0, 2, 4],
            local_time="19:00:00", timezone=zone, start_date=today,
            duration_seconds=1800, reminder_offset_seconds=900, status="active",
            idempotency_key="perosna-demo:review-notes-weekly",
            request_hash=hashlib.sha256(b"perosna-demo:review-notes-weekly").hexdigest(),
        ))

    # Record hierarchy creation events for the chronological activity feed.
    for index, (key, node) in enumerate(nodes.items()):
        event_id = demo_id(f"event:node-created:{key}")
        if await db.get(DomainEvent, event_id) is None:
            db.add(DomainEvent(
                id=event_id, owner_id=user.id, event_type="node_created",
                entity_type="node", entity_id=node.id, node_id=node.id,
                occurred_at=now - timedelta(days=20 - index),
                metadata_json={"demo": True, "nodeType": node.node_type, "title": node.title},
                idempotency_key=f"perosna-demo:node-created:{key}",
            ))
    await db.flush()


async def seed():
    async with SessionLocal() as db:
        permission_map = {}
        descriptions = {"users:read":"View user accounts","users:write":"Create, edit, or deactivate user accounts","roles:manage":"Assign or modify roles and permissions"}
        for key, description in descriptions.items():
            row = await db.scalar(select(Permission).where(Permission.key == key))
            if row is None: row = Permission(id=str(uuid4()),key=key,description=description); db.add(row)
            else: row.description = description
            permission_map[key] = row
        await db.flush()
        role_map = {}
        role_descriptions = {"admin":"Full administrative access","manager":"Can view user accounts","user":"Standard authenticated user, no elevated access"}
        for name, keys in ROLE_PERMISSIONS.items():
            role = await db.scalar(select(Role).where(Role.name == name))
            if role is None: role = Role(id=str(uuid4()),name=name,description=role_descriptions[name]); db.add(role)
            role.description = role_descriptions[name]
            role.permissions = [permission_map[key] for key in keys]
            role_map[name] = role
        email, password = os.getenv("SEED_ADMIN_EMAIL"), os.getenv("SEED_ADMIN_PASSWORD")
        if bool(email) != bool(password): raise RuntimeError("Set both SEED_ADMIN_EMAIL and SEED_ADMIN_PASSWORD, or neither.")
        if email and password:
            user = await db.scalar(select(User).where(User.email == email.lower(), User.deleted_at.is_(None)))
            if user is None:
                user = User(
                    id=str(uuid4()),
                    email=email.lower(),
                    name=os.getenv("SEED_ADMIN_NAME") or "Administrator",
                    password_hash=hash_password(password),
                )
                db.add(user)
                await db.flush()

            # Avoid accessing an unloaded async ORM relationship here.
            # Query the join table directly so seed works for both new and
            # existing users without triggering implicit async lazy loading.
            admin_role_id = role_map["admin"].id
            assigned_role_id = await db.scalar(
                select(user_roles.c.roleId).where(
                    user_roles.c.userId == user.id,
                    user_roles.c.roleId == admin_role_id,
                )
            )
            if assigned_role_id is None:
                await db.execute(
                    user_roles.insert().values(userId=user.id, roleId=admin_role_id)
                )
            if os.getenv("SEED_PEROSN_DEMO_DATA", "false").lower() in {"1", "true", "yes"}:
                await seed_perosn_workspace(db, user)
        for i,(name,code) in enumerate(STATES):
            metric = await db.scalar(select(DemoStateMetric).where(DemoStateMetric.state_code == code))
            values = {"state_name":name,"project_count":i*17%151,"activity_intensity":i*29%101}
            if metric is None: db.add(DemoStateMetric(id=str(uuid4()),state_code=code,**values))
            else:
                for key,value in values.items(): setattr(metric,key,value)
        for slug,title,kind,description,points in CHARTS:
            dataset = await db.scalar(select(DemoChartDataset).where(DemoChartDataset.slug == slug))
            if dataset is None: dataset=DemoChartDataset(id=str(uuid4()),slug=slug,title=title,chart_type=kind,description=description); db.add(dataset); await db.flush()
            else: dataset.title,dataset.chart_type,dataset.description=title,kind,description
            await db.execute(delete(DemoChartPoint).where(DemoChartPoint.dataset_id == dataset.id))
            db.add_all([DemoChartPoint(id=str(uuid4()),dataset_id=dataset.id,label=label,series=series,value=value,sort_order=i) for i,(label,series,value) in enumerate(points)])
        for slug,title,description in [("orders","Orders","A typical e-commerce order list — id, customer, amount, status, date."),("employees","Employees","A typical HR/admin employee directory."),("products","Products","A typical product catalog — name, category, price, stock, rating.")]:
            dataset = await db.scalar(select(DemoTableDataset).where(DemoTableDataset.slug == slug))
            if dataset is None: dataset=DemoTableDataset(id=str(uuid4()),slug=slug,title=title,description=description); db.add(dataset); await db.flush()
            else: dataset.title,dataset.description=title,description
            await db.execute(delete(DemoTableRow).where(DemoTableRow.dataset_id == dataset.id))
            db.add_all([DemoTableRow(id=str(uuid4()),dataset_id=dataset.id,data=row,sort_order=i) for i,row in enumerate(table_rows(slug))])
        await db.commit()
    print("perOSn roles, permissions, admin and demo datasets seeded.")
if __name__ == "__main__": asyncio.run(seed())
