#!/usr/bin/env python3

"""Test measurement parsing."""

__author__ = "Tom Goetz"
__copyright__ = "Copyright Tom Goetz"
__license__ = "GPL"

import unittest
from unittest.mock import patch

import logging
import datetime

import fitfile


root_logger = logging.getLogger()
handler = logging.FileHandler('test_utc_offset.log', 'w')
root_logger.addHandler(handler)
root_logger.setLevel(logging.DEBUG)

logger = logging.getLogger(__name__)


class FakeFields(dict):

    def __getattr__(self, name):
        return self.get(name)


class FakeMessage():

    def __init__(self, type, fields):
        self.type = type
        self.fields = FakeFields(fields)

    def __repr__(self):
        return f'type {self.type} fields {repr(self.fields)}'


class FakeFileIdMessage(FakeMessage):

    def __init__(self, timestamp, file_type):
        super().__init__(fitfile.MessageType.file_id, {'time_created': timestamp, 'type': file_type, 'product': 'product', 'serial_number': '1223456678'})


class FakeDeviceInfoMessage(FakeMessage):

    def __init__(self, timestamp):
        super().__init__(fitfile.MessageType.device_info, {'timestamp': timestamp})


class FakeMonitoringMessage(FakeMessage):

    def __init__(self, timestamp, local_timestamp):
        super().__init__(fitfile.MessageType.monitoring_info, {'timestamp': timestamp, 'local_timestamp': local_timestamp})


class FakeDeviceSettingsMessage(FakeMessage):

    def __init__(self, time_offset):
        super().__init__(fitfile.MessageType.device_settings, {'time_offset': time_offset})


class TestUtcOffset(unittest.TestCase):
    """Class for testing utc offset handling."""

    @classmethod
    def setUpClass(cls):
        pass

    def test_monitoring_file(self):
        logger.info("test_monitoring_file")
        last_message_timestamp = datetime.datetime(2026, 10, 25, 1, 1, tzinfo=datetime.timezone.utc)
        messages = [
            FakeFileIdMessage(datetime.datetime(2026, 10, 24, 22, 0, tzinfo=datetime.timezone.utc), fitfile.FileType.monitoring_b),
            FakeDeviceInfoMessage(datetime.datetime(2026, 10, 24, 22, 0, tzinfo=datetime.timezone.utc)),
            FakeMonitoringMessage(datetime.datetime(2026, 10, 24, 23, 0, tzinfo=datetime.timezone.utc),
                                  datetime.datetime(2026, 10, 25, 0, 0)),  # +1 hour offset
            FakeMonitoringMessage(last_message_timestamp, datetime.datetime(2026, 10, 25, 1, 1))  # no offset
        ]

        def parse_stub(self):
            self.data_message_context.last_timestamp
        
        with patch.object(fitfile.File, '_last_message_timestamp', return_value=last_message_timestamp),  patch.object(fitfile.File, '_parse', return_value=messages):
            file = fitfile.File('monitoring.fit', fitfile.MeasurementSystem.metric)
            logger.info("test_monitoring_file: +1 offset")
            self.assertEqual(file.utc_datetime_to_local(datetime.datetime(2026, 10, 24, 22, 0, tzinfo=datetime.timezone.utc)),
                             datetime.datetime(2026, 10, 24, 23, 0))
            logger.info("test_monitoring_file: +1 offset")
            self.assertEqual(file.utc_datetime_to_local(datetime.datetime(2026, 10, 24, 23, 0, tzinfo=datetime.timezone.utc)),
                             datetime.datetime(2026, 10, 25, 0, 0))
            logger.info("test_monitoring_file: +1 offset")
            self.assertEqual(file.utc_datetime_to_local(datetime.datetime(2026, 10, 25, 1, 0, tzinfo=datetime.timezone.utc)),
                             datetime.datetime(2026, 10, 25, 2, 0))
            logger.info("test_monitoring_file: no offset")
            self.assertEqual(file.utc_datetime_to_local(datetime.datetime(2026, 10, 25, 1, 1, tzinfo=datetime.timezone.utc)),
                             datetime.datetime(2026, 10, 25, 1, 1))
            logger.info("test_monitoring_file: no offset")
            self.assertEqual(file.utc_datetime_to_local(datetime.datetime(2026, 10, 26, 0, 0, tzinfo=datetime.timezone.utc)),
                             datetime.datetime(2026, 10, 26, 0, 0))

    def test_no_offset(self):
        logger.info("test_no_offset")
        last_message_timestamp = datetime.datetime(2026, 10, 24, 22, 0, tzinfo=datetime.timezone.utc)
        messages = [
            FakeFileIdMessage(datetime.datetime(2026, 10, 24, 22, 0, tzinfo=datetime.timezone.utc), fitfile.FileType.monitoring_b),
            FakeDeviceInfoMessage(last_message_timestamp)
        ]
        with patch.object(fitfile.File, '_last_message_timestamp', return_value=last_message_timestamp),  patch.object(fitfile.File, '_parse', return_value=messages):
            file = fitfile.File('no_offset.fit', fitfile.MeasurementSystem.metric)
            file.last_message_timestamp = last_message_timestamp
            self.assertEqual(file.utc_datetime_to_local(datetime.datetime(2026, 10, 24, 23, 0, tzinfo=datetime.timezone.utc)),
                             datetime.datetime(2026, 10, 24, 23, 0))

    def test_device_settings_offset(self):
        """Activity files have no monitoring_info message. Their offset is in the device_settings message."""
        logger.info("test_device_settings_offset")
        time_created = datetime.datetime(2026, 11, 3, 13, 0, tzinfo=datetime.timezone.utc)
        last_message_timestamp = datetime.datetime(2026, 11, 3, 13, 30, tzinfo=datetime.timezone.utc)
        messages = [
            FakeFileIdMessage(time_created, fitfile.FileType.activity),
            FakeDeviceSettingsMessage(-18000),
            FakeDeviceInfoMessage(last_message_timestamp)
        ]
        with patch.object(fitfile.File, '_last_message_timestamp', return_value=last_message_timestamp), patch.object(fitfile.File, '_parse', return_value=messages):
            file = fitfile.File('activity.fit', fitfile.MeasurementSystem.metric)
            self.assertEqual(file.time_created_local, datetime.datetime(2026, 11, 3, 8, 0))
            self.assertEqual(file.utc_datetime_to_local(last_message_timestamp), datetime.datetime(2026, 11, 3, 8, 30))

    def test_local_timestamp_before_device_settings(self):
        """A message with timestamp and local_timestamp wins over the device_settings offset."""
        logger.info("test_local_timestamp_before_device_settings")
        time_created = datetime.datetime(2026, 11, 3, 13, 0, tzinfo=datetime.timezone.utc)
        last_message_timestamp = datetime.datetime(2026, 11, 3, 13, 30, tzinfo=datetime.timezone.utc)
        messages = [
            FakeFileIdMessage(time_created, fitfile.FileType.activity),
            FakeDeviceSettingsMessage(0),
            FakeMessage(fitfile.MessageType.activity, {'timestamp': last_message_timestamp, 'local_timestamp': datetime.datetime(2026, 11, 3, 8, 30)})
        ]
        with patch.object(fitfile.File, '_last_message_timestamp', return_value=last_message_timestamp), patch.object(fitfile.File, '_parse', return_value=messages):
            file = fitfile.File('activity.fit', fitfile.MeasurementSystem.metric)
            self.assertEqual(file.time_created_local, datetime.datetime(2026, 11, 3, 8, 0))
            self.assertEqual(file.utc_datetime_to_local(last_message_timestamp), datetime.datetime(2026, 11, 3, 8, 30))

    def test_no_timestamp(self):
        logger.info("test_no_timestamp")
        messages = [FakeFileIdMessage(None, fitfile.FileType.activity)]
        with patch.object(fitfile.File, '_parse', return_value=messages):
            with self.assertRaises(fitfile.exceptions.FitFileTimestampError):
                fitfile.File('no_timestamp.fit', fitfile.MeasurementSystem.metric)


if __name__ == '__main__':
    unittest.main(verbosity=2)
