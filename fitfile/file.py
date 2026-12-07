"""Code that manages a FIT file."""

__author__ = "Tom Goetz"
__copyright__ = "Copyright Tom Goetz"
__license__ = "GPL"


import logging
import datetime

from .file_header import FileHeader
from .record_header import RecordHeader, MessageClass
from .definition_message import DefinitionMessage
from .data_message import DataMessageDecodeContext, DataMessage
from .message_type import MessageType
from .measurement import MeasurementSystem
from .fields.field_enums.file_type import FileType
from .exceptions import FitFileOffsetError, FitFileTimestampError


logger = logging.getLogger(__name__)
root_logger = logging.getLogger()

name_regex = r'\w+\.(fit|FIT)'


class TzMapping():
    """Maps UTC timestamps to a local timezone."""

    def __init__(self):
        self.map = []

    def add_utc_offset(self, timestamp_utc, utc_offset):
        logger.debug("add_utc_offset: timestamp %r utc_offset %r", timestamp_utc, utc_offset)
        if timestamp_utc is None or utc_offset is None:
            raise FitFileOffsetError(timestamp_utc, utc_offset)
        local_tz = datetime.timezone(datetime.timedelta(seconds=utc_offset))
        logger.debug("add_utc_offset: timestamp %r local_tz %r", timestamp_utc, local_tz)
        self.map.append((timestamp_utc, local_tz))

    def add_utc_ts(self, timestamp_utc, timestamp_local):
        utc_offset = (timestamp_local - timestamp_utc.replace(tzinfo=None)).total_seconds()
        self.add_utc_offset(timestamp_utc, utc_offset)

    def local_tz_for_utc_ts(self, timestamp_utc):
        _, local_tz = self.map[0]
        for (index, (mapped_timestamp_utc, mapped_local_tz)) in enumerate(self.map, start=1):
            logger.debug("local_tz_for_utc_ts: index %d timestamp %r vs mapped %r : %r",
                         index, timestamp_utc, mapped_timestamp_utc, mapped_local_tz)
            if timestamp_utc < mapped_timestamp_utc:
                break
            local_tz = mapped_local_tz
        logger.debug("local_tz_for_utc_ts: timestamp_utc %r local_tz %r", timestamp_utc, local_tz)
        return local_tz


# dynamically generated class properties
# pylint: disable=no-member
class File():
    """Object that represents a FIT file."""

    def __init__(self, filename, measurement_system=MeasurementSystem.metric):
        """
        Return a File instance by parsing a FIT file.

        Parameters:
        ----------
            filename (string): The name of the FIT file including full path.
            measurement_system (MeasurementSystem): The measurement units (metric, statute, etc) to uwe when parsing the FIT file.

        """
        self.filename = filename
        self.measurement_system = measurement_system
        self.message_types = []
        self.__seen_message_types = set()
        self.messages = []
        self.local_tz_mapping = TzMapping()
        self.data_message_context = DataMessageDecodeContext()
        logger.debug("- Started file %s", self.filename)
        for message_type in MessageType:
            vars(self)[message_type.name] = []
        data_messages = self._parse()
        self.__save_messages(data_messages)
        self.__sumarize()
        logger.debug("- Completed file %s", self.filename)

    def _parse(self):
        logger.debug("-- Parsing File %s", self.filename)
        with open(self.filename, 'rb') as file:
            self.file_header = FileHeader(file)
            self.data_size = self.file_header.data_size
            self._definition_messages = {}
            self.__dev_fields = {}
            data_consumed = 0
            self.record_count = 0
            data_messages = []
            while self.data_size > data_consumed:
                record_header = RecordHeader(file)
                local_message_num = record_header.local_message()
                data_consumed += record_header.file_size
                self.record_count += 1
                logger.debug("Parsed record %r", record_header)
                if record_header.message_class is MessageClass.definition:
                    definition_message = DefinitionMessage(record_header, self.__dev_fields, file)
                    logger.debug("  Definition [%d]: %s", local_message_num, definition_message)
                    data_consumed += definition_message.file_size
                    self._definition_messages[local_message_num] = definition_message
                else:
                    definition_message = self._definition_messages[local_message_num]
                    data_message = DataMessage(definition_message, file, self.measurement_system, self.data_message_context)
                    logger.debug("  Data [%d]: %s", local_message_num, data_message)
                    data_consumed += data_message.file_size
                    data_message_type = data_message.type
                    if data_message_type == MessageType.field_description:
                        self.__dev_fields[data_message.fields.field_definition_number] = data_message
                    logger.debug("Parsed %r", data_message_type)
                    data_messages.append(data_message)
                logger.debug("Record %d: consumed %d of %s %r", self.record_count, data_consumed, self.data_size, self.measurement_system)
            logger.debug("Last message timestamp %r", self.data_message_context.last_timestamp)
            return data_messages

    def _last_message_timestamp(self):
        last_timestamp = self.data_message_context.last_timestamp
        if not last_timestamp:
            raise FitFileTimestampError(last_timestamp)
        return last_timestamp

    def __save_messages(self, data_messages):
        for data_message in data_messages:
            self.__save_message(data_message)

    def __save_message(self, data_message):
        if data_message.type.name in vars(self):
            vars(self)[data_message.type.name].append(data_message)
        else:
            vars(self)[data_message.type.name] = [data_message]
        self.messages.append(data_message)
        if data_message.type not in self.__seen_message_types:
            self.__seen_message_types.add(data_message.type)
            self.message_types.append(data_message.type)

    def __summarize_start_stop(self, last_message_timestamp):
        if self.type is FileType.sleep:
            # Modern sleep files have a start and stop event that gives the sleep start and stop times
            if MessageType.event in self.message_types:
                self.start_time = self.event[0].fields.timestamp
                self.end_time = self.event[1].fields.timestamp
            else:
                if MessageType.sleep_data_info in self.message_types:
                    self.start_time = self.sleep_data_info[0].fields.timestamp
                else:
                    self.start_time = self.time_created
                if MessageType.sleep_end in self.message_types:
                    self.end_time = self.sleep_end[0].fields.timestamp
                else:
                    self.end_time = last_message_timestamp
        else:
            self.start_time = self.time_created
            self.end_time = last_message_timestamp
        logger.debug("--- File start %r stop %r", self.start_time, self.end_time)

    def __summarize_utc_offsets(self):
        # Messages with both timestamp and local_timestamp give the offset the device used at that time.
        timestamp_pairs = []
        for message in self.messages:
            timestamp = message.fields.get('timestamp')
            local_timestamp = message.fields.get('local_timestamp')
            if timestamp is not None and local_timestamp is not None:
                timestamp_is_invalid = message.field_values.get('timestamp').is_invalid()
                local_timestamp_is_invalid = message.field_values.get('local_timestamp').is_invalid()
                if not timestamp_is_invalid and isinstance(timestamp, datetime.datetime) and not local_timestamp_is_invalid and isinstance(local_timestamp, datetime.datetime):
                    timestamp_pairs.append((timestamp, local_timestamp, message))
        for timestamp_utc, timestamp_local, message in timestamp_pairs:
            utc_offset = (timestamp_local - timestamp_utc.replace(tzinfo=None)).total_seconds()
            if not self.local_tz_mapping.map or self.local_tz_mapping.map[-1][1].utcoffset(None).total_seconds() != utc_offset:
                logger.debug("UTC offset for UTC, local timestamp pair %r : %r for %r", timestamp_utc, utc_offset, message)
                self.local_tz_mapping.add_utc_offset(timestamp_utc, utc_offset)
        if not self.local_tz_mapping.map:
            if MessageType.device_settings in self.message_types:
                time_offset = self.device_settings[0].fields.time_offset
                logger.debug("UTC offset for device_settings %r : %r", self.end_time, time_offset)
                self.local_tz_mapping.add_utc_offset(self.end_time, time_offset)
            else:
                logger.debug("Defaulting UTC offset %r : %r", self.end_time, 0)
                self.local_tz_mapping.add_utc_offset(self.end_time, 0)

    def __sumarize(self):
        logger.debug("-- Summerizing file %s with message types %s", self.filename, self.message_types)
        first_file_id = self.file_id[0]
        self.time_created = first_file_id.fields.time_created
        self.type = first_file_id.fields.type
        self.product = first_file_id.fields.product
        self.serial_number = first_file_id.fields.serial_number
        self.device = f'{self.product}_{self.serial_number}'
        self.__summarize_start_stop(self._last_message_timestamp())
        self.__summarize_utc_offsets()
        self.time_created_local = self.utc_datetime_to_local(self.time_created)
        if MessageType.sport in self.message_types:
            self.sport_type = self.sport[0].fields.sport
            self.sub_sport_type = self.sport[0].fields.sub_sport
        else:
            self.sport_type = None
            self.sub_sport_type = None
        logger.debug("Sport %r - %r", self.sport_type, self.sub_sport_type)
        if MessageType.dev_data_id in self.message_types:
            self.dev_application_ids = [dev_data_id.fields.application_id for dev_data_id in self.dev_data_id]
        else:
            self.dev_application_ids = []
        self.dev_fields = {msg.fields.field_name: {'native_message_num': msg.fields.native_message_num, 'units': msg.fields.units}for msg in self.field_description}

    def date_span(self):
        """Return a tuple of the start and end dates of the file."""
        return (self.start_time, self.end_time)

    def utc_datetime_to_local(self, dt):
        """Return a local datetime based on the passed in UTC datetime and the file's known UTC offset."""
        if dt.tzinfo is datetime.timezone.utc:
            local_tz = self.local_tz_mapping.local_tz_for_utc_ts(dt)
            logging.debug("utc_datetime_to_local: utc_dt %r local_tz %r", dt, local_tz)
            return dt.astimezone(local_tz).replace(tzinfo=None)
        logging.debug("utc_datetime_to_local: no offset %r", dt)
        return dt.replace(tzinfo=None)

    def __getitem__(self, message_type):
        """Return the attribute named name."""
        return vars(self).get(message_type.name, [])

    def __str__(self):
        """Return a string representation of the class instance."""
        return f'File({repr(self.type)} {self.filename} {self.type} {repr(self.message_types)} dev fields {repr(self.dev_fields)})'
