from fastapi import APIRouter, HTTPException, BackgroundTasks, Depends
from tasks import agent_tasks, scheduled_tasks
from typing import Optional, Dict, List
from auth import get_current_user, CurrentUser
from auth.admin import require_admin

router = APIRouter()


@router.post("/outreach/generate-async")
async def generate_outreach_async(
    contact_id: str,
    context: str,
    current_user: CurrentUser = Depends(get_current_user),
):
    """Generate outreach message asynchronously."""
    result = agent_tasks.generate_outreach_async.delay(
        current_user["id"], contact_id, context
    )
    return {
        "message": "Outreach generation started",
        "task_id": result.id,
        "status": "processing",
    }


@router.post("/outreach/batch-generate")
async def batch_generate_outreach(
    contact_ids: List[str],
    context: str,
    current_user: CurrentUser = Depends(get_current_user),
):
    """Generate outreach for multiple contacts."""
    result = agent_tasks.batch_generate_outreach.delay(
        current_user["id"], contact_ids, context
    )
    return {
        "message": f"Batch generation started for {len(contact_ids)} contacts",
        "task_id": result.id,
        "status": "processing",
    }


@router.post("/opportunities/discover-async")
async def discover_opportunities_async(
    search_params: Dict,
    current_user: CurrentUser = Depends(get_current_user),
):
    """Discover opportunities asynchronously."""
    result = agent_tasks.discover_opportunities_async.delay(
        current_user["id"], search_params
    )
    return {
        "message": "Opportunity discovery started",
        "task_id": result.id,
        "status": "processing",
    }


@router.post("/followup/auto-generate")
async def auto_generate_followup(
    message_id: str,
    current_user: CurrentUser = Depends(get_current_user),
):
    """Auto-generate follow-up message."""
    result = agent_tasks.auto_followup_generation.delay(
        current_user["id"], message_id
    )
    return {
        "message": "Follow-up generation started",
        "task_id": result.id,
        "status": "processing",
    }


@router.get("/task/{task_id}")
async def get_task_status(
    task_id: str,
    current_user: CurrentUser = Depends(get_current_user),
):
    """
    Get status of a background task.

    Previously unauthenticated — now requires a valid session. Task IDs
    are random UUIDs so cross-tenant enumeration is impractical, but
    requiring auth is a free defense-in-depth win. (Full per-task
    ownership tracking is a Phase 4 item.)
    """
    from tasks.celery_app import celery_app

    result = celery_app.AsyncResult(task_id)
    return {
        "task_id": task_id,
        "status": result.status,
        "result": result.result if result.ready() else None,
        "info": result.info,
    }


@router.post("/scheduled/trigger/{task_name}")
async def trigger_scheduled_task(
    task_name: str,
    admin_user: CurrentUser = Depends(require_admin),
):
    """Manually trigger a scheduled task (admin only)."""
    task_map = {
        "discover_opportunities": scheduled_tasks.discover_opportunities_task,
        "check_followups": scheduled_tasks.check_followups_task,
        "send_approved_messages": scheduled_tasks.send_approved_messages_task,
        "curate_content": scheduled_tasks.curate_content_task,
        "weekly_report": scheduled_tasks.generate_weekly_report_task,
        "analyze_responses": scheduled_tasks.analyze_responses_task,
    }

    task = task_map.get(task_name)
    if not task:
        raise HTTPException(status_code=404, detail="Task not found")

    result = task.delay()
    return {
        "message": f"Task '{task_name}' triggered",
        "task_id": result.id,
        "status": "processing",
    }


@router.get("/scheduled/status")
async def get_scheduled_tasks_status(
    admin_user: CurrentUser = Depends(require_admin),
):
    """
    Get status of all scheduled tasks (admin only).

    Previously unauthenticated, which leaked the celery beat schedule —
    a useful piece of recon for an attacker. Now admin-gated.
    """
    from tasks.celery_app import celery_app

    schedule = celery_app.conf.beat_schedule
    task_status = [
        {
            "name": name,
            "task": config["task"],
            "schedule": str(config["schedule"]),
            "enabled": True,
        }
        for name, config in schedule.items()
    ]
    return {"scheduled_tasks": task_status, "count": len(task_status)}
