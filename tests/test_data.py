import zipfile

from holdings_forecast.data import read_table


def test_read_table(tmp_path):
    # 1. make a tiny fake zip
    text = "ACCESSION_NUMBER\tFILING_DATE\tSUBMISSIONTYPE\tCIK\tPERIODOFREPORT\n"
    text += "A1\t31-JAN-2019\t13F-HR\t0000123\t31-DEC-2018\n"
    with zipfile.ZipFile(tmp_path / "tiny.zip", "w") as archive:
        archive.writestr("SUBMISSION.tsv", text)

    # 2. read it with your function
    frame = read_table(tmp_path / "tiny.zip", "SUBMISSION")

    # 3. check the ID kept its zeros
    assert frame["CIK"][0] == "0000123"
