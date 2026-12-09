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


class FakeFieldValue():

    def __init__(self, value, valid=True):
        self.value = value
        self.valid = valid

    def is_invalid(self):
        return not self.valid


class FakeMessage():

    def __init__(self, type, field_values):
        self.type = type
        self.fields = FakeFields({name : field_value.value for name, field_value in field_values.items()})
        self.field_values = field_values

    def __repr__(self):
        return f'type {self.type} fields {repr(self.fields)}'


class FakeFileIdMessage(FakeMessage):

    def __init__(self, timestamp, file_type):
        super().__init__(fitfile.MessageType.file_id, {
            'time_created': FakeFieldValue(timestamp),
            'type': FakeFieldValue(file_type),
            'product': FakeFieldValue('product'),
            'serial_number': FakeFieldValue('1223456678')
            }
        )


class FakeDeviceInfoMessage(FakeMessage):

    def __init__(self, timestamp, valid=True):
        super().__init__(fitfile.MessageType.device_info, {'timestamp': FakeFieldValue(timestamp, valid)})


class FakeTimeStampPairMessage(FakeMessage):

    def __init__(self, type, timestamp, local_timestamp, valid_timestamp=True, valid_local_timestamp=True):
        super().__init__(type, {
            'timestamp': FakeFieldValue(timestamp, valid_timestamp),
            'local_timestamp': FakeFieldValue(local_timestamp, valid_local_timestamp)})


class FakeMonitoringMessage(FakeTimeStampPairMessage):

    def __init__(self, timestamp, local_timestamp, valid_timestamp=True, valid_local_timestamp=True):
        super().__init__(fitfile.MessageType.monitoring_info, timestamp, local_timestamp, valid_timestamp, valid_local_timestamp)


class FakeActivityMetricsMessage(FakeTimeStampPairMessage):

    def __init__(self, timestamp, local_timestamp, valid_timestamp=True, valid_local_timestamp=True):
        super().__init__(fitfile.MessageType.monitoring_info, timestamp, local_timestamp, valid_timestamp, valid_local_timestamp)


class FakeDeviceSettingsMessage(FakeMessage):

    def __init__(self, time_offset):
        super().__init__(fitfile.MessageType.device_settings, {'time_offset': FakeFieldValue(time_offset)})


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
            FakeMessage(fitfile.MessageType.activity, {'timestamp': FakeFieldValue(last_message_timestamp), 
                                                       'local_timestamp': FakeFieldValue(datetime.datetime(2026, 11, 3, 8, 30))})
        ]
        with patch.object(fitfile.File, '_last_message_timestamp', return_value=last_message_timestamp), patch.object(fitfile.File, '_parse', return_value=messages):
            file = fitfile.File('activity.fit', fitfile.MeasurementSystem.metric)
            self.assertEqual(file.time_created_local, datetime.datetime(2026, 11, 3, 8, 0))
            self.assertEqual(file.utc_datetime_to_local(last_message_timestamp), datetime.datetime(2026, 11, 3, 8, 30))

    def test_pairs_out_of_order(self):
        """The mapping is in time order even when the messages are not."""
        logger.info("test_pairs_out_of_order")
        last_message_timestamp = datetime.datetime(2026, 10, 25, 2, 0, tzinfo=datetime.timezone.utc)
        messages = [
            FakeFileIdMessage(datetime.datetime(2026, 10, 24, 23, 0, tzinfo=datetime.timezone.utc), fitfile.FileType.monitoring_b),
            FakeMonitoringMessage(datetime.datetime(2026, 10, 25, 1, 1, tzinfo=datetime.timezone.utc), datetime.datetime(2026, 10, 25, 1, 1)),
            FakeMonitoringMessage(datetime.datetime(2026, 10, 24, 23, 0, tzinfo=datetime.timezone.utc), datetime.datetime(2026, 10, 25, 0, 0))
        ]
        with patch.object(fitfile.File, '_last_message_timestamp', return_value=last_message_timestamp), patch.object(fitfile.File, '_parse', return_value=messages):
            file = fitfile.File('monitoring.fit', fitfile.MeasurementSystem.metric)
            self.assertEqual(file.utc_datetime_to_local(datetime.datetime(2026, 10, 25, 0, 0, tzinfo=datetime.timezone.utc)), datetime.datetime(2026, 10, 25, 1, 0))
            self.assertEqual(file.utc_datetime_to_local(datetime.datetime(2026, 10, 25, 1, 30, tzinfo=datetime.timezone.utc)), datetime.datetime(2026, 10, 25, 1, 30))

    def test_device_settings_without_time_offset(self):
        """A device_settings message without time_offset gives an offset of 0."""
        logger.info("test_device_settings_without_time_offset")
        last_message_timestamp = datetime.datetime(2026, 11, 3, 13, 30, tzinfo=datetime.timezone.utc)
        messages = [
            FakeFileIdMessage(datetime.datetime(2026, 11, 3, 13, 0, tzinfo=datetime.timezone.utc), fitfile.FileType.activity),
            FakeDeviceSettingsMessage(None),
            FakeDeviceInfoMessage(last_message_timestamp)
        ]
        with patch.object(fitfile.File, '_last_message_timestamp', return_value=last_message_timestamp), patch.object(fitfile.File, '_parse', return_value=messages):
            file = fitfile.File('activity.fit', fitfile.MeasurementSystem.metric)
            self.assertEqual(file.time_created_local, datetime.datetime(2026, 11, 3, 13, 0))


if __name__ == '__main__':
    unittest.main(verbosity=2)
