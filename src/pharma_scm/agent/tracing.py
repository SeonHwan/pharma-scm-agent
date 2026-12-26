import os

from .. import config


def enabled():
    config.load_env()
    return (bool(os.environ.get("LANGFUSE_PUBLIC_KEY")) and bool(os.environ.get("LANGFUSE_SECRET_KEY"))
            and os.environ.get("LANGFUSE_TRACING_ENABLED", "true").lower() != "false")


def trace_id_for(external_id):
    from langfuse import Langfuse

    return Langfuse.create_trace_id(seed=external_id)


def handler(trace_id=None):
    if not enabled():
        return None
    from langfuse.langchain import CallbackHandler

    return CallbackHandler(trace_context={"trace_id": trace_id} if trace_id else None)


def run_metadata(name, session_id=None, tags=None, **metadata):
    out = {"langfuse_trace_name": name, **metadata}
    if session_id:
        out["langfuse_session_id"] = session_id
    if tags:
        out["langfuse_tags"] = list(tags)
    return out


def score_grade(trace_id, grade):
    if not (enabled() and trace_id):
        return
    from langfuse import get_client

    client = get_client()
    client.create_score(name="pass", value=float(grade["pass"]), trace_id=trace_id, data_type="BOOLEAN",
                        comment=grade["reason"] or None)
    client.create_score(name="format_ok", value=float(grade["format_ok"]), trace_id=trace_id, data_type="BOOLEAN")
    if grade.get("tool_exact") is not None:
        client.create_score(name="tool_exact", value=float(grade["tool_exact"]), trace_id=trace_id,
                            data_type="BOOLEAN")


def flush():
    if enabled():
        from langfuse import get_client

        get_client().flush()
