from app.short_answer_suggest import suggest_short_answer_score, text_similarity


def test_text_similarity_identical_and_empty():
    assert text_similarity("栈是后进先出", "栈是后进先出") >= 0.95
    assert text_similarity("", "参考") == 0.0
    assert text_similarity("答案", "") == 0.0


def test_suggest_by_reference_answer():
    result = suggest_short_answer_score(
        student_answer="栈后进先出，队列先进先出",
        reference_answer="栈是后进先出（LIFO），队列是先进先出（FIFO）",
        qa_rubrics=None,
        max_score=10,
    )
    assert result["method"] == "reference"
    assert 4 <= result["suggested_score"] <= 10
    assert "建议" in result["summary"]


def test_suggest_by_rubrics_awards_matched_points():
    result = suggest_short_answer_score(
        student_answer="栈是后进先出 LIFO，队列是先进先出 FIFO，例如浏览器后退是栈。",
        reference_answer="简述栈与队列",
        qa_rubrics=[
            {"title": "结构对比", "points": 5, "description": "提到后进先出与先进先出"},
            {"title": "举例", "points": 5, "description": "给出栈或队列的实际例子"},
        ],
        max_score=10,
    )
    assert result["method"] == "rubrics"
    assert result["suggested_score"] >= 5
    assert len(result["rubric_hits"]) == 2
    assert sum(hit["awarded"] for hit in result["rubric_hits"]) >= 5
    # Structure keywords (后进先出 / 先进先出) should nearly fill the first rubric.
    assert result["rubric_hits"][0]["awarded"] >= 4


def test_suggest_empty_student_is_zero():
    result = suggest_short_answer_score(
        student_answer="  ",
        reference_answer="参考答案",
        qa_rubrics=None,
        max_score=8,
    )
    assert result["suggested_score"] == 0
    assert result["method"] == "empty"
