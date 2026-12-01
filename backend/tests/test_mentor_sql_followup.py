"""SQL follow-up: a requested example query must contain a SELECT (live failure 2026-12-01)."""
import sqlite3
from types import SimpleNamespace

import pytest

from app.services.mentor_safe_lessons import SQL_SELECT_EXAMPLE, requested_sql_query
from app.services.mentor_service import retrieval_query

LIVE_DRAFT = ("Sure! Here's a simple SQL query to create a table and insert some data:\n\n```sql\n"
              "CREATE TABLE Students (id SERIAL PRIMARY KEY, name VARCHAR(100), age INTEGER);\n"
              "INSERT INTO Students (name, age) VALUES ('Alice', 25);\n```")


def _history(*questions):
    return [SimpleNamespace(role='user', content=q) for q in questions]


def test_live_follow_up_gets_select_example_and_keeps_draft():
    question = 'Give me one example query for it.'
    topic = retrieval_query(question, _history('What is SQL?'))
    added = requested_sql_query(question, topic, LIVE_DRAFT, 'en')
    assert added and 'SELECT' in added and '```sql' in added


@pytest.mark.parametrize('language', ['en', 'hinglish', 'hi'])
def test_all_supported_languages(language):
    assert 'SELECT' in requested_sql_query('Give me an example query', 'What is SQL?', LIVE_DRAFT, language)


def test_unknown_language_is_not_guessed():
    assert requested_sql_query('Give me an example query', 'What is SQL?', LIVE_DRAFT, 'fr') is None


def test_draft_with_select_is_unchanged():
    assert requested_sql_query('Example query for it', 'What is SQL?', 'SELECT * FROM t;', 'en') is None


def test_it_without_sql_context_is_not_treated_as_sql():
    question = 'Give me one example query for it.'
    topic = retrieval_query(question, _history('What is a Python dictionary?'))
    assert requested_sql_query(question, topic, 'd = {"a": 1}', 'en') is None


@pytest.mark.parametrize('question', ['Give me an example INSERT query in SQL', 'Show a SQL query to create a table',
                                      'Example SQL query to delete a row'])
def test_explicit_write_statements_are_respected(question):
    assert requested_sql_query(question, question, LIVE_DRAFT, 'en') is None


def test_no_query_request_no_addition():
    assert requested_sql_query('What is SQL?', 'What is SQL?', 'SQL is a language.', 'en') is None


def test_prepared_example_is_valid_sql_with_stated_result():
    db = sqlite3.connect(':memory:')
    db.execute('CREATE TABLE students (name TEXT, age INTEGER)')
    db.executemany('INSERT INTO students VALUES (?, ?)', [('Ravi', 19), ('Asha', 21), ('Meera', 16)])
    rows = db.execute(SQL_SELECT_EXAMPLE).fetchall()
    # "name and age of every student aged 18 or more, sorted by name"
    assert rows == [('Asha', 21), ('Ravi', 19)]
