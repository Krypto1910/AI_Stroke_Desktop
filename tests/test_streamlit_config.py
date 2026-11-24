from streamlit import config


def test_upload_limit_is_500_mb():
    assert config.get_option("server.maxUploadSize") == 500
