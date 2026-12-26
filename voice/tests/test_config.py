import pytest

from adam_voice.config import MissingModel, load_config


def test_missing_model_names_setup_command(tmp_path):
    (tmp_path / "config.toml").write_text('models_dir = "models"\n[vad]\nmodel = "vad/x.onnx"\n')
    config = load_config(tmp_path / "config.toml")
    with pytest.raises(MissingModel, match="python -m adam_voice.setup"):
        config.require(config["vad"]["model"])
