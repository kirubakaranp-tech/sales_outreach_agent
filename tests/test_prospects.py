import pytest

from outreach import prospects
from outreach.prospects import check_row, load_prospects


def write_csv(tmp_path, text):
    path = tmp_path / "prospects.csv"
    path.write_text(text, encoding="utf-8")
    return path


def test_the_real_file_has_10_valid_and_1_invalid_row():
    valid, invalid = load_prospects()
    assert len(valid) == 10
    assert len(invalid) == 1
    assert invalid[0]["problem"] == "invalid email: nikhil.shah.oscorp.example"


def test_valid_rows_are_cleaned():
    valid, invalid = load_prospects()
    assert valid[0] == {"company": "Acme", "contact_name": "Ravi Menon", "email": "ravi.menon@acme.example",
                        "industry": "Warehouse robots", "size": 1200}


@pytest.mark.parametrize("row, problem", [
    ({"company": "", "contact_name": "A", "email": "a@b.com", "industry": "X", "size": "5"}, "missing company"),
    ({"company": "C", "contact_name": "A", "email": "a@b", "industry": "X", "size": "5"}, "invalid email: a@b"),
    ({"company": "C", "contact_name": "A", "email": "a@b.com", "industry": "X", "size": "many"},
     "size must be a number: many"),
    ({"company": "C", "contact_name": "A", "email": "a@b.com", "industry": "X", "size": "5"}, None),
])
def test_check_row(row, problem):
    assert check_row(row) == problem


def test_a_missing_column_stops_loading(tmp_path):
    path = write_csv(tmp_path, "company,email\nAcme,a@b.com\n")
    with pytest.raises(ValueError, match="the column contact_name is missing"):
        load_prospects(path)


def test_invalid_rows_get_their_line_number(tmp_path):
    path = write_csv(tmp_path, "company,contact_name,email,industry,size\nA,B,c@d.com,E,1\nA,,c@d.com,E,1\n")
    valid, invalid = load_prospects(path)
    assert len(valid) == 1
    assert invalid[0]["row"] == 3


def test_main_prints_the_expected_line(capsys):
    prospects.main()
    output = capsys.readouterr().out
    assert "Loaded 10 prospects (1 invalid row skipped)" in output
    assert "Invalid row 12" in output
