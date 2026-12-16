from streamlit.testing.v1 import AppTest


def run(body: str) -> AppTest:
    """Run a tiny Streamlit script with the real Streamlit (no double): what a page would do."""
    return AppTest.from_string(f"import ui\nui.html({body!r})\n").run()


def test_an_empty_body_is_skipped_instead_of_failing_the_page():
    # Streamlit's st.html raises "The body parameter is required" on "", which broke a club with no stored page data
    at = run("")
    assert not at.exception
    assert len(at.get("html")) == 0


def test_a_body_is_rendered():
    at = run("<p>Hej</p>")
    assert not at.exception
    assert len(at.get("html")) == 1
