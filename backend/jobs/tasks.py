from celery import group, shared_task
from django.utils import timezone

from jobs import sources
from jobs.models import FetchRun, Job


@shared_task
def ping():
    return "pong"


@shared_task
def fetch_source(source_name: str) -> dict:
    run = FetchRun.objects.create(source=source_name)
    try:
        items = sources.SOURCES[source_name]()
        urls = [i["url"] for i in items]

        # Find which URLs already exist BEFORE inserting
        existing_urls = set(
            Job.objects.filter(url__in=urls).values_list("url", flat=True)
        )
        new_items = [Job(**i) for i in items if i["url"] not in existing_urls]

        Job.objects.bulk_create(new_items, ignore_conflicts=True)

        run.status = "success"
        run.jobs_found = len(items)
        run.jobs_new = len(new_items)
        run.finished_at = timezone.now()
        run.save()

        return {"source": source_name, "found": run.jobs_found, "new": run.jobs_new}

    except Exception as e:
        run.status = "failed"
        run.error = str(e)[:1000]
        run.finished_at = timezone.now()
        run.save()
        raise


@shared_task
def fetch_all_sources() -> list[str]:
    task_group = group(fetch_source.s(name) for name in sources.SOURCES)
    group_result = task_group.apply_async()
    return [res.id for res in group_result.results]
