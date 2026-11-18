#!/usr/bin/env python3
"""
Unit тесты для адаптера
"""
import pytest
from main import SearchRequest

def test_search_request_defaults():
    """Тест дефолтных значений SearchRequest"""
    # Минимальный запрос
    req = SearchRequest(query="test")
    assert req.query == "test"
    assert req.max_results == 10
    assert req.include_raw_content == False
    assert req.content_format == "markdown"  # По умолчанию теперь markdown
    
def test_search_request_custom():
    """Тест кастомных значений SearchRequest"""
    req = SearchRequest(
        query="custom search",
        max_results=5,
        include_raw_content=True,
        content_format="text"
    )
    assert req.query == "custom search"
    assert req.max_results == 5
    assert req.include_raw_content == True
    assert req.content_format == "text"

def test_content_format_validation():
    """Тест валидации content_format"""
    # Валидные значения
    req1 = SearchRequest(query="test", content_format="text")
    assert req1.content_format == "text"
    
    req2 = SearchRequest(query="test", content_format="markdown")
    assert req2.content_format == "markdown"
    
    # Невалидное значение должно вызвать ошибку
    try:
        SearchRequest(query="test", content_format="invalid")
        assert False, "Должна быть ошибка валидации"
    except ValueError:
        pass  # Ожидаемое поведение

def test_markdown_default():
    """Тест что markdown теперь по умолчанию"""
    req = SearchRequest(query="test")
    assert req.content_format == "markdown"
    
    print("✅ Все unit тесты прошли!")

def test_searxng_params_time_range_set_and_unset():
    """time_range попадает в параметры только когда задан"""
    from main import searxng_params

    base = {
        "q": "x",
        "format": "json",
        "engines": "google",
        "pageno": 1,
        "language": "auto",
        "safesearch": 1,
        "categories": "general",
    }
    assert searxng_params("x", "google", None) == base
    assert searxng_params("x", "google", None, None) == base
    assert searxng_params("x", "google", None, "week") == {**base, "time_range": "week"}


@pytest.mark.parametrize(
    "days,expected", [(1, "day"), (5, "week"), (20, "month"), (200, "year")]
)
def test_days_maps_to_time_range(days, expected):
    assert SearchRequest(query="t", days=days).effective_time_range() == expected


def test_time_range_beats_days():
    req = SearchRequest(query="t", time_range="month", days=1)
    assert req.effective_time_range() == "month"


def test_no_time_range_by_default():
    assert SearchRequest(query="t").effective_time_range() is None


def test_invalid_time_range_rejected():
    from pydantic import ValidationError

    with pytest.raises(ValidationError):
        SearchRequest(query="t", time_range="decade")


def test_published_date_copied_and_none_when_missing():
    from main import SearchResult, published_date_of

    assert published_date_of({"publishedDate": "2026-11-01T10:00:00"}) == "2026-11-01T10:00:00"
    assert published_date_of({"pubdate": "2026-10-01"}) == "2026-10-01"
    assert published_date_of({"url": "u"}) is None
    r = SearchResult(url="u", title="t", content="c", score=0.9)
    assert r.model_dump()["published_date"] is None


if __name__ == "__main__":
    test_search_request_defaults()
    test_search_request_custom() 
    test_content_format_validation()
    test_markdown_default()
    print("🎉 Все тесты успешно завершены!")