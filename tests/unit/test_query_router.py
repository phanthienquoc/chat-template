import pytest

from rag_core.retrieval.router import QueryIntent, route_query


@pytest.mark.parametrize(
    "query",
    [
        "What is the total revenue by month?",
        "Count orders grouped by region",
        "How many customers purchased in 2026?",
        "Show the year-over-year trend",
        "Tính tổng doanh thu theo tháng",
        "Trung bình chi phí của mỗi phòng ban là bao nhiêu?",
        "Đếm số lượng đơn hàng theo khu vực",
        "Thống kê xu hướng doanh thu",
        "So sánh doanh thu theo năm",
    ],
)
def test_analytical_queries_route_to_sql(query):
    assert route_query(query) is QueryIntent.ANALYTICAL


@pytest.mark.parametrize(
    "query",
    [
        "Explain the refund policy",
        "Find documents about onboarding",
        "Who owns this process?",
        "Tài liệu mô tả chính sách hoàn tiền",
        "Ai phụ trách quy trình phê duyệt?",
        "Giải thích cách tính doanh thu trong tài liệu",
    ],
)
def test_semantic_queries_route_to_rag(query):
    assert route_query(query) is QueryIntent.SEMANTIC


def test_router_rejects_empty_query():
    with pytest.raises(ValueError):
        route_query("  ")
