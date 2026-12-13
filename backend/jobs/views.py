"""Views for /jobs (Week 1) and /fetch, /tasks, /sources (Week 2)."""

from celery.result import AsyncResult

from rest_framework.response import Response
from rest_framework import mixins, viewsets
from rest_framework.decorators import api_view
from rest_framework import status
from django.db.models import Count

from jobs import sources
from jobs.tasks import fetch_all_sources, fetch_source
from .models import FetchRun, Job
from .serializers import JobSerializer


class JobViewSet(
    mixins.ListModelMixin,      # GET    /jobs
    mixins.RetrieveModelMixin,  # GET    /jobs/{id}
    mixins.CreateModelMixin,    # POST   /jobs
    mixins.DestroyModelMixin,   # DELETE /jobs/{id}
    viewsets.GenericViewSet,
):
    """All /jobs endpoints. No PUT/PATCH on purpose: jobs are read-only after saving.

    TODO Week 1 (WEEK1.md Step 8): set these class attributes
        queryset = Job.objects.all()                 (ordering comes from Meta)
        serializer_class = JobSerializer
        search_fields = ["title", "company"]          -> ?search=python
        ordering_fields = ["created_at", "posted_at"] -> ?ordering=-posted_at

    That is all Week 1 needs: the mixins already give you
    200 / 201 / 204 / 400 / 404 with the right bodies. Read the mixin source
    once (Ctrl+click ListModelMixin) to see what DRF does for you.

    TODO Week 3: override list() for the Redis cache (see jobs/cache.py):
        key = cache_key(request.query_params)
        cached = cache.get(key) -> return Response(cached)
        otherwise response = super().list(...); cache.set(key, response.data, JOBS_CACHE_SECONDS)
    TODO Week 3: in perform_create() and perform_destroy(), call bump_jobs_version()
        so old cached pages are never shown again, and queue match_new_jobs for new jobs.
    """

    queryset = Job.objects.all()
    serializer_class = JobSerializer
    search_fields = ["title" , "company"]
    ordering_fields = ["created_at" , "posted_at"]


# ---------------- Week 2 ----------------

@api_view(["POST"])
def start_fetch(request):
    """POST /fetch?source=all|arbeitnow|remoteok -> 202 {"task_id": "...", "source": "..."}

    - 400 {"detail": "Unknown source"} if not "all" and not in sources.SOURCES
    - "all" -> fetch_all_sources.delay(); one name -> fetch_source.delay(name)
    - Return right away with status=202. Never wait for the task here.
    Interview topic: why 202 Accepted and not 200 OK?
    """
    source = request.query_params.get("source", "all").lower().strip()

    if source != "all" and source not in sources.SOURCES:
        return Response(
            {"detail": "Unknown source"},
            status=status.HTTP_400_BAD_REQUEST,
        )

    if source == "all":
        task = fetch_all_sources.delay()
    else:
        task = fetch_source.delay(source)

    return Response(
        {"task_id": task.id, "source": source},
        status=status.HTTP_202_ACCEPTED,
    )
    


@api_view(["GET"])
def task_status(request, task_id):
    """GET /tasks/{task_id} -> 200 {"task_id", "state", "result"}

    from celery.result import AsyncResult; r = AsyncResult(task_id)
    state is PENDING / STARTED / RETRY / SUCCESS / FAILURE.
    result only when state == "SUCCESS" (else null). Never send the raw error text
    of a FAILURE to the client: it can leak internal details.
    """
    res = AsyncResult(task_id)

    return Response(
        {
            "task_id": task_id,
            "state": res.state,
            "result": res.result if res.state == "SUCCESS" else None,
        },
        status=status.HTTP_200_OK,
    )


@api_view(["GET"])
def list_sources(request):
    """GET /sources -> 200 [{"name", "jobs", "last_run_at", "last_status"}, ...]

    - jobs per source: Job.objects.values("source").annotate(n=Count("id"))
    - latest run per source: FetchRun.objects.order_by("source", "-started_at")
                             .distinct("source")   (PostgreSQL-only DISTINCT ON)
    - include every name in sources.SOURCES, even with 0 jobs and no runs
    """
    jobs_per_source = {
        j["source"]: j["n"]
        for j in Job.objects.values("source").annotate(n=Count("id"))
    }
    latest_run_per_source = {
        r.source: r
        for r in FetchRun.objects.order_by("source", "-started_at").distinct("source")
    }

    sources_list = []
    for name in sources.SOURCES:
        run = latest_run_per_source.get(name)
        sources_list.append(
            {
                "name": name,
                "jobs": jobs_per_source.get(name, 0),
                "last_run_at": run.started_at if run else None,
                "last_status": run.status if run else None,
            }
        )

    return Response(sources_list, status=status.HTTP_200_OK)
