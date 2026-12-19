"""TS02 checkpoint state contains persisted references, never copied source corpora."""
from typing import Annotated,TypedDict


def merge_agents(left,right):
    for agent,value in right.items():
        if agent in left and left[agent]['run_id']!=value['run_id']:raise ValueError('Cannot merge discovery branches from different runs')
    return {**left,**right}


class WorkflowState(TypedDict,total=False):
    thread_id: str
    run_id: str
    snapshot_id: str
    agents: Annotated[dict,merge_agents]
    proposal_version: int
    review_status: str
    approval_id: str
    publication_status: str
    metadata_ref: str
    execution_events_ref: str
    usage_ref: str
    review_decision_ref: str
    ontology_version: str | None
    graph_version: str | None
    publication_requested: bool
