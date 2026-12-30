"""The web page. It only talks to the API, never to the database or the model."""

import os
import re
from pathlib import Path
from typing import Any

import httpx
import streamlit as st
import yaml

API_URL = os.getenv("API_URL", "http://localhost:8000")
EXAMPLES_FILE = Path(__file__).resolve().parents[1] / "data" / "example_questions.yaml"
MAX_LENGTH = 500
# Longer than the API's own limit of 60 seconds a question, plus one retry of the answer.
TIMEOUT = 150


class ServiceError(Exception):
    """The API could not help. The message is safe to show."""


def call_api(method: str, path: str, body: dict[str, str] | None = None) -> Any:  # noqa: ANN401
    try:
        response = httpx.request(method, f"{API_URL}{path}", json=body, timeout=TIMEOUT)
    except httpx.HTTPError as error:
        raise ServiceError("The service is not reachable. Please try again in a minute.") from error
    if response.status_code == 422:
        raise ServiceError(f"Please type a question of 3 to {MAX_LENGTH} characters.")
    if response.status_code == 503:
        raise ServiceError(response.json()["detail"])
    if response.is_error:
        raise ServiceError("Something went wrong. Please try again.")
    return response.json()


def plain(text: str) -> str:
    """Stop text from a document or the model being read as page formatting or links."""
    return re.sub(r"([\\`*_{}\[\]()<>#+\-.!|$~:&])", r"\\\1", text)


def show_answer(result: dict[str, Any]) -> None:
    if result["recorded"]:
        st.badge("Recorded answer", icon=":material/history:", color="gray")
    st.markdown(f"#### {plain(result['answer'])}")
    st.caption(
        "Every quote below was checked against the document's text. "
        "Table rows are written out with their column names."
    )
    for number, citation in enumerate(result["citations"], start=1):
        label = f"Source {number}: {plain(citation['title'])}, page {citation['page']}"
        with st.expander(label, expanded=number == 1):
            st.markdown(f"> {plain(citation['quote'])}")
            st.link_button("Open the PDF at this page", citation["source_url"])


def show_refusal(result: dict[str, Any]) -> None:
    st.warning(f"**No answer given.** {plain(result['message'])}", icon=":material/search_off:")
    st.markdown("Documents searched:")
    st.markdown("\n".join(f"- {plain(title)}" for title in result["documents_searched"]))


def show_passages(result: dict[str, Any]) -> None:
    st.info(plain(result["message"]), icon=":material/info:")
    st.markdown("These passages are the closest matches. They may not answer the question.")
    for passage in result["passages"]:
        with st.expander(f"{plain(passage['title'])}, page {passage['page']}"):
            st.markdown(plain(passage["text"]).replace("\n", "\n\n"))
            st.link_button("Open the PDF at this page", passage["source_url"])


def show_documents() -> None:
    documents = call_api("GET", "/documents")
    for document in documents:
        if document["replaced_by"] is None:
            st.markdown(
                f"[{plain(document['title'])}]({document['source_url']})  \n"
                f"In force from {document['effective_date']}. {plain(document['publisher'])}"
            )
    older = [plain(d["title"]) for d in documents if d["replaced_by"]]
    if older:
        st.caption(f"Replaced, so never used for answers: {'; '.join(older)}")


def choose_example() -> None:
    """Runs before the page is drawn, so the question box can be filled in."""
    st.session_state.question = st.session_state.example
    st.session_state.ask_now = True
    st.session_state.example = None  # so the same example can be picked again


def main() -> None:
    st.set_page_config(page_title="Policy document assistant", page_icon=":material/policy:")
    st.header("Policy document assistant")
    st.markdown(
        "Ask about PMJJBY, PMSBY, Atal Pension Yojana, PMFBY crop insurance or the Ayushman Vay "
        "Vandana Card. Every answer shows the page it came from."
    )

    try:
        recorded_only = call_api("GET", "/health")["answers"] == "recorded"
    except ServiceError as error:
        st.error(str(error))
        st.stop()
    if recorded_only:
        st.info("Demo: the example questions have recorded answers. Other questions show passages.")

    st.selectbox(
        "Example questions",
        yaml.safe_load(EXAMPLES_FILE.read_text(encoding="utf-8")),
        index=None,
        placeholder="Pick an example",
        key="example",
        on_change=choose_example,
    )
    with st.form("ask"):
        st.text_area("Or type your question", key="question", max_chars=MAX_LENGTH, height=80)
        submitted = st.form_submit_button("Ask", type="primary")
        st.caption(
            "Do not type personal details. "
            + (
                "In this demo, your question stays on this computer."
                if recorded_only
                else "Your question is sent to Google Gemini, and on the free tier Google may "
                "use it to improve its products."
            )
        )
    if submitted or st.session_state.pop("ask_now", False):
        try:
            with st.spinner("Searching the documents"):
                result = call_api("POST", "/ask", {"question": st.session_state.question})
        except ServiceError as error:
            st.error(str(error))
        else:
            show = {"answered": show_answer, "refused": show_refusal, "unavailable": show_passages}
            show[result["status"]](result)

    st.divider()
    st.caption(
        "This is not official advice. Check the linked document, your bank or the scheme's "
        "helpline before you act."
    )
    with st.expander("Documents and dates"):
        try:
            show_documents()
        except ServiceError as error:
            st.error(str(error))


main()
