"""Static checks for the ESP-SR AFE configuration lifetime."""

from pathlib import Path
import unittest


ROOT = Path(__file__).resolve().parents[1]


class AfeMemoryLifecycleTests(unittest.TestCase):
    def test_wake_word_releases_builder_config_after_printing(self):
        source = (ROOT / "firmware/body/main/audio/wake_words/afe_wake_word.cc").read_text(
            encoding="utf-8"
        )
        create = source.index("afe_data_ = afe_iface_->create_from_config(afe_config);")
        printed = source.index("afe_config_print(afe_config);", create)
        released = source.index("afe_config_free(afe_config);", printed)
        task = source.index('"audio_detection"', released)
        self.assertLess(create, printed)
        self.assertLess(printed, released)
        self.assertLess(released, task)

    def test_voice_processor_releases_builder_config_before_task(self):
        source = (ROOT / "firmware/body/main/audio/processors/afe_audio_processor.cc").read_text(
            encoding="utf-8"
        )
        create = source.index("afe_data_ = afe_iface_->create_from_config(afe_config);")
        released = source.index("afe_config_free(afe_config);", create)
        task = source.index('"audio_communication"', released)
        self.assertLess(create, released)
        self.assertLess(released, task)

    def test_each_afe_creation_has_one_matching_release(self):
        for relative in (
            "firmware/body/main/audio/wake_words/afe_wake_word.cc",
            "firmware/body/main/audio/processors/afe_audio_processor.cc",
        ):
            source = (ROOT / relative).read_text(encoding="utf-8")
            self.assertEqual(source.count("create_from_config(afe_config)"), 1, relative)
            self.assertEqual(source.count("afe_config_free(afe_config)"), 1, relative)


if __name__ == "__main__":
    unittest.main()
