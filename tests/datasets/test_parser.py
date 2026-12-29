import pytest

from app.datasets.parser import (
    DatasetImportError,
    parse_dataset_file,
    parse_jsonl,
    parse_csv,
)


def test_parse_valid_jsonl():

    content = """
{"external_id":"q1","input":{"question":"Capital of Ghana?"},"reference_answer":"Accra"}
{"external_id":"q2","input":{"question":"Capital of Nigeria?"},"reference_answer":"Abuja"}
"""

    examples = parse_jsonl(content)

    assert len(examples) == 2

    assert examples[0].external_id == "q1"

    assert examples[0].input == {
        "question": "Capital of Ghana?"
    }

    assert examples[0].reference_answer == "Accra"


def test_parse_jsonl_with_string_input():

    content = (
        '{"input":"What is the capital of Ghana?"}\n'
    )

    examples = parse_jsonl(content)

    assert examples[0].input == {
        "text": "What is the capital of Ghana?"
    }


def test_parse_jsonl_rejects_invalid_json():

    content = """
{"input":"Valid example"}
this is not valid JSON
"""

    with pytest.raises(DatasetImportError):
        parse_jsonl(content)


def test_parse_jsonl_rejects_non_object():

    content = """
["not", "an", "object"]
"""

    with pytest.raises(DatasetImportError):
        parse_jsonl(content)


def test_parse_jsonl_rejects_missing_input():

    content = """
{"reference_answer":"Accra"}
"""

    with pytest.raises(DatasetImportError):
        parse_jsonl(content)


def test_parse_jsonl_rejects_duplicate_external_ids():

    content = """
{"external_id":"q1","input":"Question 1"}
{"external_id":"q1","input":"Question 2"}
"""

    with pytest.raises(DatasetImportError):
        parse_dataset_file(
            "dataset.jsonl",
            content.encode("utf-8"),
        )


def test_parse_valid_csv():

    content = """external_id,input,reference_answer,metadata
q1,"What is the capital of Ghana?","Accra","{}"
q2,"What is the capital of Nigeria?","Abuja","{}"
"""

    examples = parse_csv(content)

    assert len(examples) == 2

    assert examples[0].input == {
        "text": "What is the capital of Ghana?"
    }

    assert examples[0].reference_answer == "Accra"


def test_parse_csv_json_input():

    content = (
        'input,reference_answer\n'
        '"{""question"":""Capital of Ghana?""}",Accra\n'
    )

    examples = parse_csv(content)

    assert examples[0].input == {
        "question": "Capital of Ghana?"
    }


def test_parse_csv_requires_input_column():

    content = """question,reference_answer
Capital of Ghana?,Accra
"""

    with pytest.raises(DatasetImportError):
        parse_csv(content)


def test_parse_csv_rejects_invalid_metadata():

    content = """input,metadata
Question,"not valid JSON"
"""

    with pytest.raises(DatasetImportError):
        parse_csv(content)


def test_parse_dataset_file_rejects_unsupported_format():

    with pytest.raises(DatasetImportError):
        parse_dataset_file(
            "dataset.xlsx",
            b"some content",
        )


def test_parse_dataset_file_rejects_invalid_encoding():

    with pytest.raises(DatasetImportError):
        parse_dataset_file(
            "dataset.jsonl",
            b"\xff\xfe",
        )

def test_parse_jsonl_reference_doc_ids_list_and_grades():

    content = (
        '{"input":{"q":"a"},"reference_doc_ids":["d1","d2"]}\n'
        '{"input":{"q":"b"},"reference_doc_ids":{"d1":2,"d3":0}}\n'
        '{"input":{"q":"c"},"reference_doc_ids":[]}\n'
        '{"input":{"q":"d"}}\n'
    )

    examples = parse_jsonl(content)

    assert examples[0].reference_doc_ids == ["d1", "d2"]
    assert examples[1].reference_doc_ids == {"d1": 2.0, "d3": 0.0}
    assert examples[2].reference_doc_ids == []
    assert examples[3].reference_doc_ids is None


@pytest.mark.parametrize(
    ("value", "message"),
    [
        ('["d1","d1"]', "duplicate"),
        ('["d1"," "]', "blank"),
        ('{"d1":-1}', "0 or more"),
        ('"d1"', "reference_doc_ids"),
    ],
)
def test_parse_jsonl_rejects_invalid_reference_doc_ids(value, message):

    content = f'{{"input":{{"q":"a"}},"reference_doc_ids":{value}}}\n'

    with pytest.raises(DatasetImportError, match=message):
        parse_jsonl(content)


def test_parse_csv_reference_doc_ids_column():

    content = (
        "input,reference_doc_ids\n"
        'q1,"[""d1"",""d2""]"\n'
        "q2,\n"
    )

    examples = parse_csv(content)

    assert examples[0].reference_doc_ids == ["d1", "d2"]
    assert examples[1].reference_doc_ids is None


def test_parse_csv_rejects_invalid_reference_doc_ids_json():

    content = "input,reference_doc_ids\nq1,not-json\n"

    with pytest.raises(DatasetImportError, match="JSON list"):
        parse_csv(content)
