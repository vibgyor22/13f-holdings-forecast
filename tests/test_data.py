import io
import zipfile

from sell_forecast import data
from sell_forecast.data import read_table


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


def test_download_data_skips_saved_files(tmp_path, monkeypatch) -> None:
    # Fake settings and a fake website, so nothing is really downloaded
    config = {"paths": {"zips": str(tmp_path)}}
    monkeypatch.setattr(data, "load_config", lambda: config)
    urls = []

    def fake_urlopen(request, timeout):
        urls.append(request.full_url)
        return io.BytesIO(b"zip")

    monkeypatch.setattr(data.urllib.request, "urlopen", fake_urlopen)
    (tmp_path / "2013q2_form13f.zip").write_bytes(b"old")

    data.download_data("Test test@example.com")

    assert len(urls) == len(data.FILES) - 1
    assert (tmp_path / "2013q2_form13f.zip").read_bytes() == b"old"
