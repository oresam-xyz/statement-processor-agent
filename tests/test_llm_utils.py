from statement_processor.llm_utils import extract_json_array, extract_json_object


class TestExtractJsonArray:
    def test_clean_array(self):
        result = extract_json_array('[{"a": 1}, {"a": 2}]')
        assert result == [{"a": 1}, {"a": 2}]

    def test_with_surrounding_text(self):
        result = extract_json_array('Here is the result: [{"category": "FOOD"}] done.')
        assert result == [{"category": "FOOD"}]

    def test_no_array(self):
        assert extract_json_array("no json here") is None

    def test_invalid_json(self):
        assert extract_json_array("[invalid json}") is None


class TestExtractJsonObject:
    def test_clean_object(self):
        result = extract_json_object('{"key": "value"}')
        assert result == {"key": "value"}

    def test_with_surrounding_text(self):
        result = extract_json_object('Result: {"description": "SPAR", "category": "FOOD"} end')
        assert result == {"description": "SPAR", "category": "FOOD"}

    def test_no_object(self):
        assert extract_json_object("no json here") is None

    def test_invalid_json(self):
        assert extract_json_object("{invalid}") is None
