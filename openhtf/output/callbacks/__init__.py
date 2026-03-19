# Copyright 2016 Google Inc. All Rights Reserved.

# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at

#     http://www.apache.org/licenses/LICENSE-2.0

# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.
"""This module contains support for various built-in output mechanisms.

Here, a base OutputToFile class is implemented to provide simple output to
a file via the pickle serialization mechanism. It can be subclassed to implement
alternative serialization schemes, see json_factory.py and mfg_inspector.py for
examples.
"""

from collections.abc import Iterable
import contextlib
import pickle
import shutil
import tempfile
import typing
from typing import BinaryIO, Callable, Iterator, Optional, Text, Union

from openhtf import util
from openhtf.core import test_record
from openhtf.util import data

SerializedTestRecord = Union[Text, bytes, Iterator[Union[Text, bytes]]]


# TODO(wallacbe): Switch to util
class Atomic(object):
  """Class that does atomic write in a contextual manner."""

  def __init__(self, filename: Text):
    self.filename = filename
    self.temp = tempfile.NamedTemporaryFile(delete=False)

  def write(self, write_data: Union[Text, bytes]) -> int:
    if isinstance(write_data, str):
      write_data = write_data.encode()
    return self.temp.write(write_data)

  def close(self) -> None:
    self.temp.close()
    shutil.move(self.temp.name, self.filename)


class CloseAttachments(object):
  """Close the attachment files associated with a test record."""

  def __call__(self, test_rec: test_record.TestRecord) -> None:
    for phase_rec in test_rec.phases:
      for attachment in phase_rec.attachments.values():
        attachment.close()


class OutputToFile(object):
    """Output the given TestRecord to a file.

  Instances of this class are intended to be used as an output callback
  (see Test.add_output_callbacks) to output TestRecord results to a file.
  This base implementation outputs the TestRecord by serializing it via
  the pickle module.  Subclasses may change this by overriding the
  serialize_test_record() method.  Additionally, subclasses may implement
  more complex file naming mechanisms by overriding the open_file() method.

  Attributes:
    filename_pattern: A string or callable that returns a string that defines
      filename pattern with placeholders to be replaced by test run metadata
      values.  Exclusive with output_file.
    output_file: A file object.  Exclusive with filename_pattern.
  """

    def __init__(self, filename_pattern_or_file: Union[Text, Callable[...,
        Text], BinaryIO]):
        """Initialize the OutputToFile with either a filename pattern or a file object."""
        if hasattr(filename_pattern_or_file, 'write'):
            # It's a file object
            self.output_file = filename_pattern_or_file
            self.filename_pattern = None
        else:
            # It's a string or callable
            self.filename_pattern = filename_pattern_or_file
            self.output_file = None

    @staticmethod
    def serialize_test_record(test_rec: test_record.TestRecord
        ) ->SerializedTestRecord:
        """Override method to alter how test records are serialized to file data."""
        return pickle.dumps(test_rec)

    @staticmethod
    def open_file(filename: Text) ->Atomic:
        """Override method to alter file open behavior or file types."""
        return Atomic(filename)

    def create_file_name(self, test_rec: test_record.TestRecord) ->Text:
        """Use filename_pattern and test_rec to create filename."""
        if callable(self.filename_pattern):
            pattern = self.filename_pattern()
        else:
            pattern = self.filename_pattern
        
        # Replace common placeholders with test record metadata
        # The test record has a 'station_id' attribute and other metadata
        filename = pattern
        if hasattr(test_rec, 'station_id') and test_rec.station_id:
            filename = filename.replace('{station_id}', str(test_rec.station_id))
        if hasattr(test_rec, 'test_name') and test_rec.test_name:
            filename = filename.replace('{test_name}', str(test_rec.test_name))
        if hasattr(test_rec, 'start_time') and test_rec.start_time:
            filename = filename.replace('{start_time}', str(test_rec.start_time))
        if hasattr(test_rec, 'end_time') and test_rec.end_time:
            filename = filename.replace('{end_time}', str(test_rec.end_time))
        
        return filename

    @contextlib.contextmanager
    def open_output_file(self, test_rec: test_record.TestRecord) ->Iterator[
        Union[Atomic, BinaryIO]]:
        """Open file based on pattern."""
        if self.output_file is not None:
            yield self.output_file
        else:
            filename = self.create_file_name(test_rec)
            atomic_file = self.open_file(filename)
            yield atomic_file
            atomic_file.close()

    def __call__(self, test_rec: test_record.TestRecord) ->None:
        """Output the test record to a file."""
        # Close any attachment files first
        close_attachments = CloseAttachments()
        close_attachments(test_rec)
        
        # Serialize the test record
        serialized = self.serialize_test_record(test_rec)
        
        # Write to file
        with self.open_output_file(test_rec) as f:
            f.write(serialized)
