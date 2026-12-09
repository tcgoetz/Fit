"""Test decoding of FIT data messages."""

__author__ = "Philippe Auriach"
__copyright__ = "Copyright Tom Goetz"
__license__ = "GPL"

import io
import unittest

from fitfile import MeasurementSystem
from fitfile.record_header import RecordHeader
from fitfile.definition_message import DefinitionMessage
from fitfile.data_message import DataMessage, DataMessageDecodeContext


MONITORING = 55
HRV_STATUS_SUMMARY = 370
UINT16 = 0x84
UINT32 = 0x86


def decode_message(global_message_number, field_definitions, data, context):
    """Decode a data message from its definition, given as (field number, size, base type) tuples, and its little endian data."""
    definition = bytes([0x40, 0, 0]) + global_message_number.to_bytes(2, 'little') + bytes([len(field_definitions)])
    for field_definition in field_definitions:
        definition += bytes(field_definition)
    file = io.BytesIO(definition + bytes([0x00]) + data)
    definition_message = DefinitionMessage(RecordHeader(file), {}, file)
    RecordHeader(file)
    return DataMessage(definition_message, file, MeasurementSystem.metric, context)


class TestDataMessage(unittest.TestCase):
    """Class for testing FIT data message decoding."""

    def test_hrv_status_summary(self):
        definitions = [(number, 2, UINT16) for number in (0, 1, 2, 3, 4, 5, 8)]
        data = b''.join((value * 128).to_bytes(2, 'little') for value in (52, 56, 85, 46, 48, 59))
        data += (28300).to_bytes(2, 'little')
        message = decode_message(HRV_STATUS_SUMMARY, definitions, data, DataMessageDecodeContext())
        self.assertEqual(message.fields, {
            'weekly_average': 52,
            'last_night_average': 56,
            'last_night_5_min_high': 85,
            'baseline_low_upper': 46,
            'baseline_balanced_lower': 48,
            'baseline_balanced_upper': 59,
            'unknown_8': 28300,
        })

    def test_timestamp_16_is_relative_to_the_first_one_after_a_timestamp(self):
        context = DataMessageDecodeContext()
        absolute = decode_message(MONITORING, [(253, 4, UINT32)], (1000000000).to_bytes(4, 'little'), context)
        first = decode_message(MONITORING, [(26, 2, UINT16)], (100).to_bytes(2, 'little'), context)
        second = decode_message(MONITORING, [(26, 2, UINT16)], (160).to_bytes(2, 'little'), context)
        self.assertEqual(first.fields.timestamp, absolute.fields.timestamp)
        self.assertEqual((second.fields.timestamp - absolute.fields.timestamp).total_seconds(), 60)

    def test_invalid_timestamp_16_falls_back_to_the_last_timestamp(self):
        context = DataMessageDecodeContext()
        first = decode_message(MONITORING, [(253, 4, UINT32)], (1000000000).to_bytes(4, 'little'), context)
        second = decode_message(MONITORING, [(26, 2, UINT16)], (0xFFFF).to_bytes(2, 'little'), context)
        self.assertEqual(second.fields.timestamp, first.fields.timestamp)


if __name__ == '__main__':
    unittest.main(verbosity=2)
