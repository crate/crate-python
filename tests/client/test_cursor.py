# -*- coding: utf-8; -*-
#
# Licensed to CRATE Technology GmbH ("Crate") under one or more contributor
# license agreements.  See the NOTICE file distributed with this work for
# additional information regarding copyright ownership.  Crate licenses
# this file to you under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.  You may
# obtain a copy of the License at
#
#   http://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS, WITHOUT
# WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.  See the
# License for the specific language governing permissions and limitations
# under the License.
#
# However, if you have executed another commercial license agreement
# with Crate these terms will supersede the license and you may use the
# software solely pursuant to the terms of the relevant commercial agreement.

import datetime
import uuid
import zoneinfo
from ipaddress import IPv4Address
from unittest import mock

import pytest
import pytz

from crate.client import connect
from crate.client.converter import (
    DataType,
    DefaultTypeConverter,
    _to_bit_string,
    _to_uuid,
)
from crate.client.exceptions import ProgrammingError


def test_cursor_fetch(mocked_connection):
    """Verify fetchone/fetchmany behaviour"""
    cursor = mocked_connection.cursor()
    response = {
        "col_types": [4, 5],
        "cols": ["name", "address"],
        "rows": [["foo", "10.10.10.1"], ["bar", "10.10.10.2"]],
        "rowcount": 2,
        "duration": 123,
    }
    with mock.patch.object(
        mocked_connection.client, "sql", return_value=response
    ):
        cursor.execute("")
        assert cursor.fetchone() == ["foo", "10.10.10.1"]
        assert cursor.fetchmany() == [
            ["bar", "10.10.10.2"],
        ]


def test_cursor_description(mocked_connection):
    cursor = mocked_connection.cursor()
    response = {
        "col_types": [4, 5],
        "cols": ["name", "address"],
        "rows": [["foo", "10.10.10.1"], ["bar", "10.10.10.2"]],
        "rowcount": 2,
        "duration": 123,
    }
    with mock.patch.object(
        mocked_connection.client, "sql", return_value=response
    ):
        cursor.execute("")
        assert len(cursor.description) == len(response["cols"])
        assert len(cursor.description[0]) == 7  # It's 7 by convention.
        for expected_name, name in zip(
            response["cols"], cursor.description, strict=False
        ):
            assert expected_name == name[0]

        cursor.close()

        assert cursor.description is None


def test_cursor_description_type_codes(mocked_connection):
    """Verify raw type codes pass through, arrays as nested lists."""
    cursor = mocked_connection.cursor()
    response = {
        "col_types": [4, [100, 5]],
        "cols": ["name", "addresses"],
        "rows": [["foo", ["10.10.10.1"]]],
        "rowcount": 1,
        "duration": 123,
    }
    with mock.patch.object(
        mocked_connection.client, "sql", return_value=response
    ):
        cursor.execute("")
        assert [column[1] for column in cursor.description] == [4, (100, 5)]


def test_cursor_description_nested_array_type(mocked_connection):
    """Verify nested arrays pass through as nested tuples."""
    cursor = mocked_connection.cursor()
    response = {
        "col_types": [[100, [100, 9]]],
        "cols": ["matrix"],
        "rows": [[[[1, 2], [3]]]],
        "rowcount": 1,
        "duration": 123,
    }
    with mock.patch.object(
        mocked_connection.client, "sql", return_value=response
    ):
        cursor.execute("")
        assert [column[1] for column in cursor.description] == [(100, (100, 9))]


def test_cursor_description_extra_col_types(mocked_connection):
    """Verify trailing entries beyond the column count are ignored."""
    cursor = mocked_connection.cursor()
    response = {
        "col_types": [4, 5, 6],
        "cols": ["name", "address"],
        "rows": [["foo", "10.10.10.1"]],
        "rowcount": 1,
        "duration": 123,
    }
    with mock.patch.object(
        mocked_connection.client, "sql", return_value=response
    ):
        cursor.execute("")
        assert [column[1] for column in cursor.description] == [4, 5]


def test_cursor_description_after_executemany(mocked_connection):
    """Verify description is empty after executemany."""
    cursor = mocked_connection.cursor()
    response = {
        "cols": [],
        "duration": 123,
        "results": [{"rowcount": 1}],
    }
    with mock.patch.object(
        mocked_connection.client, "sql", return_value=response
    ):
        cursor.executemany("", [["foo"]])
        assert cursor.description == ()


@pytest.mark.parametrize(
    "response, expected",
    [
        pytest.param(
            {
                "cols": ["name", "address"],
                "rows": [["foo", "10.10.10.1"]],
                "rowcount": 1,
                "duration": 123,
            },
            [None, None],
            id="col-types-absent",
        ),
        pytest.param(
            {
                "col_types": None,
                "cols": ["name", "address"],
                "rows": [["foo", "10.10.10.1"]],
                "rowcount": 1,
                "duration": 123,
            },
            [None, None],
            id="col-types-null",
        ),
        pytest.param(
            {
                "col_types": [4],
                "cols": ["name", "address"],
                "rows": [["foo", "10.10.10.1"]],
                "rowcount": 1,
                "duration": 123,
            },
            [4, None],
            id="col-types-short",
        ),
    ],
)
def test_cursor_description_degrades_type_codes(
    mocked_connection, response, expected
):
    """Verify type codes degrade per-column to None, never raise."""
    cursor = mocked_connection.cursor()
    with mock.patch.object(
        mocked_connection.client, "sql", return_value=response
    ):
        cursor.execute("")
        assert [column[1] for column in cursor.description] == expected


def test_cursor_description_unknown_type_code(mocked_connection):
    """Verify type codes this client does not know pass through unchanged."""
    cursor = mocked_connection.cursor()
    response = {
        "col_types": [999, 4],
        "cols": ["foo", "name"],
        "rows": [["n/a", "foo"]],
        "rowcount": 1,
        "duration": 123,
    }
    with mock.patch.object(
        mocked_connection.client, "sql", return_value=response
    ):
        cursor.execute("")
        assert [column[1] for column in cursor.description] == [999, 4]


def test_cursor_description_is_hashable(mocked_connection):
    """Verify cursor description is hashable."""
    cursor = mocked_connection.cursor()
    response = {
        "col_types": [4, [100, 5], [100, [100, 9]]],
        "cols": ["name", "addresses", "matrix"],
        "rows": [["foo", ["10.10.10.1"], [[1, 2], [3]]]],
        "rowcount": 1,
        "duration": 123,
    }
    with mock.patch.object(
        mocked_connection.client, "sql", return_value=response
    ):
        cursor.execute("")
        for column in cursor.description:
            hash(column)


def test_cursor_rowcount(mocked_connection):
    """Verify the logic of cursor.rowcount"""
    cursor = mocked_connection.cursor()
    response = {
        "col_types": [4, 5],
        "cols": ["name", "address"],
        "rows": [["foo", "10.10.10.1"], ["bar", "10.10.10.2"]],
        "rowcount": 2,
        "duration": 123,
    }
    with mock.patch.object(
        mocked_connection.client, "sql", return_value=response
    ):
        cursor.execute("")
        assert cursor.rowcount == len(response["rows"])

        cursor._result = None
        assert cursor.rowcount == -1

        cursor.execute("")
        cursor._result = {}
        assert cursor.rowcount == -1

        cursor.execute("")
        cursor.close()
        assert cursor.rowcount == -1


def test_cursor_executemany(mocked_connection):
    """
    Verify executemany.
    """
    response = {
        "col_types": [],
        "cols": [],
        "duration": 123,
        "results": [{"rowcount": 1, "rowcount:": 1}],
    }
    with mock.patch.object(
        mocked_connection.client, "sql", return_value=response
    ):
        cursor = mocked_connection.cursor()
        result = cursor.executemany("some sql", ())

        assert isinstance(result, list)
        assert response["results"] == result


def test_executemany_with_named_params(mocked_connection):
    """
    Verify that executemany() translates pyformat %(name)s placeholders to
    positional $N markers and converts each dict row to a positional list.

    """
    response = {
        "col_types": [],
        "cols": [],
        "duration": 123,
        "results": [{"rowcount": 1}, {"rowcount": 1}],
    }
    with mock.patch.object(
        mocked_connection.client, "sql", return_value=response
    ):
        cursor = mocked_connection.cursor()
        cursor.executemany(
            "INSERT INTO characters (name, age) VALUES (%(name)s, %(age)s)",
            [
                {"name": "Arthur", "age": 42},
                {"name": "Bill", "age": 35},
            ],
        )
        sql, _params, bulk_args = mocked_connection.client.sql.call_args[0]
        assert sql == "INSERT INTO characters (name, age) VALUES ($1, $2)"
        assert bulk_args == [["Arthur", 42], ["Bill", 35]]


def test_executemany_with_named_params_missing_key(mocked_connection):
    """
    Verify that executemany() raises ProgrammingError when a row is missing a
    key that appears as a placeholder in the SQL.
    """
    cursor = mocked_connection.cursor()
    with pytest.raises(
        ProgrammingError, match="Named parameter 'age' not found"
    ):
        cursor.executemany(
            "INSERT INTO characters (name, age) VALUES (%(name)s, %(age)s)",
            [
                {"name": "Arthur", "age": 42},
                {"name": "Bill"},  # missing 'age'
            ],
        )
    mocked_connection.client.sql.assert_not_called()


def test_executemany_with_named_params_repeated(mocked_connection):
    """
    Verify that a placeholder name used multiple times in the SQL maps to the
    same $N position in every occurrence, and the value appears only once in
    each row's positional list.
    """
    response = {
        "col_types": [],
        "cols": [],
        "duration": 123,
        "results": [{"rowcount": 1}, {"rowcount": 1}],
    }
    with mock.patch.object(
        mocked_connection.client, "sql", return_value=response
    ):
        cursor = mocked_connection.cursor()
        cursor.executemany(
            "INSERT INTO t (a, b) VALUES (%(x)s, %(x)s)",
            [{"x": 1}, {"x": 2}],
        )
        sql, _params, bulk_args = mocked_connection.client.sql.call_args[0]
        assert sql == "INSERT INTO t (a, b) VALUES ($1, $1)"
        assert bulk_args == [[1], [2]]


def test_executemany_with_mixed_param_types(mocked_connection):
    """
    Verify that executemany() raises a clear ProgrammingError when the
    parameter sequence mixes dicts and non-dicts while the SQL uses pyformat.
    """
    cursor = mocked_connection.cursor()
    with pytest.raises(
        ProgrammingError, match="All bulk parameter rows must be dicts"
    ):
        cursor.executemany(
            "INSERT INTO characters (name) VALUES (%(name)s)",
            [{"name": "Arthur"}, ["Trillian"]],  # second row is a list
        )
    mocked_connection.client.sql.assert_not_called()


def test_create_with_timezone_as_datetime_object(mocked_connection):
    """
    The cursor can return timezone-aware `datetime` objects when requested.
    Switching the time zone at runtime on the cursor object is possible.
    Here: Use a `datetime.timezone` instance.
    """
    tz_mst = datetime.timezone(datetime.timedelta(hours=7), name="MST")
    cursor = mocked_connection.cursor(time_zone=tz_mst)

    assert cursor.time_zone.tzname(None) == "MST"
    assert cursor.time_zone.utcoffset(None) == datetime.timedelta(seconds=25200)

    cursor.time_zone = datetime.timezone.utc

    assert cursor.time_zone.tzname(None) == "UTC"
    assert cursor.time_zone.utcoffset(None) == datetime.timedelta(0)


def test_create_with_timezone_as_pytz_object(mocked_connection):
    """
    The cursor can return timezone-aware `datetime` objects when requested.
    Here: Use a `pytz.timezone` instance.
    """

    cursor = mocked_connection.cursor(
        time_zone=pytz.timezone("Australia/Sydney")
    )
    assert cursor.time_zone.tzname(None) == "Australia/Sydney"

    # Apparently, when using `pytz`, the timezone object does not return
    # an offset. Nevertheless, it works, as demonstrated per doctest in
    # `cursor.txt`.
    assert cursor.time_zone.utcoffset(None) is None


def test_create_with_timezone_as_zoneinfo_object(mocked_connection):
    """
    The cursor can return timezone-aware `datetime` objects when requested.
    Here: Use a `zoneinfo.ZoneInfo` instance.
    """
    cursor = mocked_connection.cursor(
        time_zone=zoneinfo.ZoneInfo("Australia/Sydney")
    )
    assert cursor.time_zone.key == "Australia/Sydney"


def test_create_with_timezone_as_utc_offset_success(mocked_connection):
    """
    Verify the cursor can return timezone-aware `datetime` objects when
    requested.

    Here: Use a UTC offset in string format.
    """

    cursor = mocked_connection.cursor(time_zone="+0530")
    assert cursor.time_zone.tzname(None) == "+0530"
    assert cursor.time_zone.utcoffset(None) == datetime.timedelta(seconds=19800)

    cursor = mocked_connection.cursor(time_zone="-1145")
    assert cursor.time_zone.tzname(None) == "-1145"
    assert cursor.time_zone.utcoffset(None) == datetime.timedelta(
        days=-1, seconds=44100
    )


def test_create_with_timezone_as_utc_offset_failure(mocked_connection):
    """
    Verify the cursor trips when trying to use invalid UTC offset strings.
    """

    with pytest.raises(ValueError) as err:
        mocked_connection.cursor(time_zone="foobar")
        assert err == "Time zone 'foobar' is given in invalid UTC offset format"

    with pytest.raises(ValueError) as err:
        mocked_connection.cursor(time_zone="+abcd")
        assert (
            err
            == "Time zone '+abcd' is given in invalid UTC offset format: "
            + "invalid literal for int() with base 10: '+ab'"
        )


def test_create_with_timezone_connection_cursor_precedence(mocked_connection):
    """
    Verify that the time zone specified on the cursor object instance
    takes precedence over the one specified on the connection instance.
    """
    connection = connect(
        client=mocked_connection.client,
        time_zone=pytz.timezone("Australia/Sydney"),
    )
    cursor = connection.cursor(time_zone="+0530")
    assert cursor.time_zone.tzname(None) == "+0530"
    assert cursor.time_zone.utcoffset(None) == datetime.timedelta(seconds=19800)


def test_execute_with_args(mocked_connection):
    """
    Verify that `cursor.execute` is called with the right parameters.
    """
    cursor = mocked_connection.cursor()
    statement = "select * from locations where position = ?"
    cursor.execute(statement, 1)
    mocked_connection.client.sql.assert_called_once_with(statement, 1, None)


def test_execute_with_bulk_args(mocked_connection):
    """
    Verify that `cursor.execute` is called with the right parameters
    when passing `bulk_parameters`.
    """
    cursor = mocked_connection.cursor()
    statement = "select * from locations where position = ?"
    cursor.execute(statement, bulk_parameters=[[1]])
    mocked_connection.client.sql.assert_called_once_with(statement, None, [[1]])


def test_execute_with_pyformat_sql_and_bulk_parameters(mocked_connection):
    """
    cursor.execute() converts %(name)s SQL to $N when bulk_parameters is
    provided. Rows are already positional; only the SQL needs conversion.
    """
    cursor = mocked_connection.cursor()
    sql = "INSERT INTO t (id, val) VALUES (%(id)s, %(val)s)"
    bulk = [[1, "hello"], [2, "world"]]
    cursor.execute(sql, bulk_parameters=bulk)
    mocked_connection.client.sql.assert_called_once_with(
        "INSERT INTO t (id, val) VALUES ($1, $2)", None, bulk
    )


def test_execute_with_pyformat_sql_and_dict_bulk_parameters(mocked_connection):
    """
    cursor.execute() with pyformat SQL and dict-format bulk_parameters converts
    both the SQL template (%(x)s → $N) and the rows (dicts → positional lists).
    """
    cursor = mocked_connection.cursor()
    sql = "INSERT INTO t (id, val) VALUES (%(id)s, %(val)s)"
    bulk = [{"id": 1, "val": "hello"}, {"id": 2, "val": "world"}]
    cursor.execute(sql, bulk_parameters=bulk)
    mocked_connection.client.sql.assert_called_once_with(
        "INSERT INTO t (id, val) VALUES ($1, $2)",
        None,
        [[1, "hello"], [2, "world"]],
    )


def test_execute_with_dict_bulk_parameters_mixed_types_raises(
    mocked_connection,
):
    """
    cursor.execute() raises ProgrammingError when bulk_parameters mixes
    dict and non-dict rows with pyformat SQL.
    """
    cursor = mocked_connection.cursor()
    with pytest.raises(
        ProgrammingError, match="All bulk parameter rows must be dicts"
    ):
        cursor.execute(
            "INSERT INTO t (id) VALUES (%(id)s)",
            bulk_parameters=[{"id": 1}, [2]],
        )
    mocked_connection.client.sql.assert_not_called()


def test_execute_with_pyformat_sql_and_bulk_parameters_no_placeholders(
    mocked_connection,
):
    """
    SQL without %(name)s placeholders is passed through unchanged
    even when bulk_parameters is provided.
    """
    cursor = mocked_connection.cursor()
    sql = "INSERT INTO t (id, val) VALUES (?, ?)"
    bulk = [[1, "hello"], [2, "world"]]
    cursor.execute(sql, bulk_parameters=bulk)
    mocked_connection.client.sql.assert_called_once_with(sql, None, bulk)


def test_execute_custom_converter(mocked_connection):
    """
    Verify that a custom converter is correctly applied when passed to a cursor.
    """
    # Extends the DefaultTypeConverter
    converter = DefaultTypeConverter(
        {
            DataType.BIT: lambda value: (
                value is not None and int(value[2:-1], 2) or None
            )
        }
    )
    cursor = mocked_connection.cursor(converter=converter)
    response = {
        "col_types": [4, 5, 11, 25],
        "cols": ["name", "address", "timestamp", "bitmask"],
        "rows": [
            ["foo", "10.10.10.1", 1658167836758, "B'0110'"],
            [None, None, None, None],
        ],
        "rowcount": 1,
        "duration": 123,
    }

    with mock.patch.object(
        mocked_connection.client, "sql", return_value=response
    ):
        cursor.execute("")
        result = cursor.fetchall()

        assert result == [
            [
                "foo",
                IPv4Address("10.10.10.1"),
                datetime.datetime(
                    2022,
                    7,
                    18,
                    18,
                    10,
                    36,
                    758000,
                    tzinfo=datetime.timezone.utc,
                ),
                6,
            ],
            [None, None, None, None],
        ]


def test_execute_time_converter(mocked_connection):
    """
    Verify that CrateDB's TIMETZ wire format
    ``[microseconds, tz_offset_seconds]`` is decoded to a ``datetime.time``
    object by ``DefaultTypeConverter``.
    """
    converter = DefaultTypeConverter()
    cursor = mocked_connection.cursor(converter=converter)
    response = {
        "col_types": [20],
        "cols": ["t"],
        "rows": [
            [[45045000000, 0]],  # 12:30:45 UTC
            [[45045123456, 7200]],  # 12:30:45.123456 +02:00
            [None],
        ],
        "rowcount": 3,
        "duration": 1,
    }

    with mock.patch.object(
        mocked_connection.client, "sql", return_value=response
    ):
        cursor.execute("")
        result = cursor.fetchall()

    assert result == [
        [datetime.time(12, 30, 45, 0, tzinfo=datetime.timezone.utc)],
        [
            datetime.time(
                12,
                30,
                45,
                123456,
                tzinfo=datetime.timezone(datetime.timedelta(hours=2)),
            )
        ],
        [None],
    ]


def test_execute_bit_converter(mocked_connection):
    """
    Verify that CrateDB's BIT wire format B'0110' is decoded to a plain
    string of 0/1 digits by DefaultTypeConverter.
    """
    converter = DefaultTypeConverter()
    cursor = mocked_connection.cursor(converter=converter)
    response = {
        "col_types": [25, 25, 25],
        "cols": ["b1", "b8", "b64"],
        "rows": [
            ["B'0'", "B'00000001'", "B'{}'".format("1" * 64)],
            [None, None, None],
        ],
        "rowcount": 2,
        "duration": 1,
    }

    with mock.patch.object(
        mocked_connection.client, "sql", return_value=response
    ):
        cursor.execute("")
        result = cursor.fetchall()

    assert result == [
        ["0", "00000001", "1" * 64],
        [None, None, None],
    ]


@pytest.mark.parametrize(
    ("wire_value", "expected"),
    [
        ("B'0'", "0"),
        ("B'0110'", "0110"),
        ("B'" + "1" * 64 + "'", "1" * 64),
        (None, None),
        ("", ""),
        ("0110", "0110"),
        ("B''", ""),
        ("B'0110", "B'0110"),
        ("b'0110'", "b'0110'"),
        ("B'0notbits1'", "B'0notbits1'"),
        ("B'0110' OR 1=1", "B'0110' OR 1=1"),
        ("B'01\n10'", "B'01\n10'"),
        ("B'0110'\n", "B'0110'\n"),
    ],
)
def test_bit_converter_values(wire_value, expected):
    """Verify _to_bit_string edge cases directly."""
    assert _to_bit_string(wire_value) == expected


def test_bit_converter_registered_by_default():
    """Verify DataType.BIT resolves to the BIT converter"""
    converter = DefaultTypeConverter()
    assert converter.get(DataType.BIT.value) is _to_bit_string


def test_bit_converter_can_be_overridden(mocked_connection):
    """
    Verify a user-supplied mapping still wins over the registered default
    """
    converter = DefaultTypeConverter({DataType.BIT: lambda value: "custom"})
    cursor = mocked_connection.cursor(converter=converter)
    response = {
        "col_types": [25],
        "cols": ["b"],
        "rows": [["B'0110'"]],
        "rowcount": 1,
        "duration": 1,
    }

    with mock.patch.object(
        mocked_connection.client, "sql", return_value=response
    ):
        cursor.execute("")
        assert cursor.fetchone() == ["custom"]


def test_bit_array_with_converter(mocked_connection):
    """Verify ARRAY(BIT) is handled through the generic collection path."""
    converter = DefaultTypeConverter()
    cursor = mocked_connection.cursor(converter=converter)
    response = {
        "col_types": [[100, 25]],
        "cols": ["flags"],
        "rows": [
            [["B'0001'", "B'1000'", None]],
            [None],
        ],
        "rowcount": 2,
        "duration": 1,
    }

    with mock.patch.object(
        mocked_connection.client, "sql", return_value=response
    ):
        cursor.execute("")
        result = cursor.fetchall()

    assert result == [[["0001", "1000", None]], [None]]


def test_bit_without_converter(mocked_connection):
    """
    Verify that without an explicit converter, values stay untouched.
    """
    cursor = mocked_connection.cursor()
    response = {
        "col_types": [25],
        "cols": ["b"],
        "rows": [["B'0110'"]],
        "rowcount": 1,
        "duration": 1,
    }

    with mock.patch.object(
        mocked_connection.client, "sql", return_value=response
    ):
        cursor.execute("")
        assert cursor.fetchone() == ["B'0110'"]


@pytest.mark.parametrize(
    ("type_id", "wire_value"),
    [
        (17, "1 day 00:00:00"),
        (18, ["over", "U", "unreserved"]),
        (28, [0.1, 0.2]),
        (30, "int4"),
    ],
    ids=["interval", "row", "float_vector", "regtype"],
)
def test_pass_through_data_types(mocked_connection, type_id, wire_value):
    """
    Verify that types without a dedicated converter are passed through
    unchanged instead of raising.
    """
    converter = DefaultTypeConverter()
    cursor = mocked_connection.cursor(converter=converter)
    response = {
        "col_types": [type_id],
        "cols": ["foo"],
        "rows": [[wire_value]],
        "rowcount": 1,
        "duration": 123,
    }
    with mock.patch.object(
        mocked_connection.client, "sql", return_value=response
    ):
        cursor.execute("")
        assert cursor.fetchone() == [wire_value]


def test_pass_through_data_types_registered_in_enum():
    """Verify the enum stays in sync with the documented type identifiers."""
    assert DataType(17) is DataType.INTERVAL
    assert DataType(18) is DataType.ROW
    assert DataType(28) is DataType.FLOAT_VECTOR
    assert DataType(29) is DataType.UUID
    assert DataType(30) is DataType.REGTYPE


def test_float_vector_with_time_zone(mocked_connection):
    """
    Verify a `FLOAT_VECTOR` column on a timezone-aware cursor.
    """
    cursor = mocked_connection.cursor(time_zone="+0000")
    response = {
        "col_types": [28],
        "cols": ["embedding"],
        "rows": [[[0.1, 0.2]]],
        "rowcount": 1,
        "duration": 123,
    }
    with mock.patch.object(
        mocked_connection.client, "sql", return_value=response
    ):
        cursor.execute("")
        assert cursor.fetchone() == [[0.1, 0.2]]


UUID_STR = "a5b3c1e0-1b7f-4f3e-9a2d-6c4e8f0a1b2c"


def test_execute_uuid_converter(mocked_connection):
    """
    Verify that CrateDB's UUID wire format is decoded to `uuid.UUID`.
    """
    converter = DefaultTypeConverter()
    cursor = mocked_connection.cursor(converter=converter)
    response = {
        "col_types": [29],
        "cols": ["id"],
        "rows": [[UUID_STR], [None]],
        "rowcount": 2,
        "duration": 1,
    }
    with mock.patch.object(
        mocked_connection.client, "sql", return_value=response
    ):
        cursor.execute("")
        result = cursor.fetchall()

    assert result == [[uuid.UUID(UUID_STR)], [None]]


def test_uuid_converter_registered_by_default():
    """Verify DataType.UUID resolves to the UUID converter"""
    converter = DefaultTypeConverter()
    assert converter.get(DataType.UUID.value) is _to_uuid


def test_uuid_converter_can_be_overridden(mocked_connection):
    """Verify a user-supplied UUID converter wins over the default."""
    converter = DefaultTypeConverter({DataType.UUID: lambda value: "custom"})
    cursor = mocked_connection.cursor(converter=converter)
    response = {
        "col_types": [29],
        "cols": ["id"],
        "rows": [[UUID_STR]],
        "rowcount": 1,
        "duration": 1,
    }
    with mock.patch.object(
        mocked_connection.client, "sql", return_value=response
    ):
        cursor.execute("")
        assert cursor.fetchone() == ["custom"]


def test_uuid_array_with_converter(mocked_connection):
    """Verify UUID decoding inside an ARRAY column."""
    converter = DefaultTypeConverter()
    cursor = mocked_connection.cursor(converter=converter)
    response = {
        "col_types": [[100, 29]],
        "cols": ["ids"],
        "rows": [[[UUID_STR, None]]],
        "rowcount": 1,
        "duration": 1,
    }
    with mock.patch.object(
        mocked_connection.client, "sql", return_value=response
    ):
        cursor.execute("")
        assert cursor.fetchone() == [[uuid.UUID(UUID_STR), None]]


def test_uuid_without_converter(mocked_connection):
    """Verify that without an explicit converter, values stay untouched."""
    cursor = mocked_connection.cursor()
    response = {
        "col_types": [29],
        "cols": ["id"],
        "rows": [[UUID_STR]],
        "rowcount": 1,
        "duration": 1,
    }
    with mock.patch.object(
        mocked_connection.client, "sql", return_value=response
    ):
        cursor.execute("")
        assert cursor.fetchone() == [UUID_STR]


def test_uuid_converter_invalid_value(mocked_connection):
    """
    Verify an unparseable value raises, matching the `IP` converter's
    behaviour rather than passing malformed data through.
    """
    converter = DefaultTypeConverter()
    cursor = mocked_connection.cursor(converter=converter)
    response = {
        "col_types": [29],
        "cols": ["id"],
        "rows": [["not-a-uuid"]],
        "rowcount": 1,
        "duration": 1,
    }
    with mock.patch.object(
        mocked_connection.client, "sql", return_value=response
    ):
        cursor.execute("")
        with pytest.raises(ValueError, match="badly formed hexadecimal"):
            cursor.fetchone()


def test_execute_with_converter_and_unknown_data_type(mocked_connection):
    """
    Verify that a type identifier unknown to this client degrades to the
    default converter.
    """
    converter = DefaultTypeConverter()

    # Create a `Cursor` object with converter.
    cursor = mocked_connection.cursor(converter=converter)

    response = {
        "col_types": [999],
        "cols": ["foo"],
        "rows": [
            ["n/a"],
        ],
        "rowcount": 1,
        "duration": 123,
    }
    with mock.patch.object(
        mocked_connection.client, "sql", return_value=response
    ):
        cursor.execute("")
        assert cursor.fetchone() == ["n/a"]


def test_execute_array_with_converter(mocked_connection):
    converter = DefaultTypeConverter()
    cursor = mocked_connection.cursor(converter=converter)
    response = {
        "col_types": [4, [100, 5]],
        "cols": ["name", "address"],
        "rows": [["foo", ["10.10.10.1", "10.10.10.2"]]],
        "rowcount": 1,
        "duration": 123,
    }
    with mock.patch.object(
        mocked_connection.client, "sql", return_value=response
    ):
        cursor.execute("")
        result = cursor.fetchone()

        assert result == [
            "foo",
            [IPv4Address("10.10.10.1"), IPv4Address("10.10.10.2")],
        ]


def test_execute_array_with_converter_invalid(mocked_connection):
    converter = DefaultTypeConverter()
    cursor = mocked_connection.cursor(converter=converter)
    response = {
        "col_types": [4, [6, 5]],
        "cols": ["name", "address"],
        "rows": [["foo", ["10.10.10.1", "10.10.10.2"]]],
        "rowcount": 1,
        "duration": 123,
    }
    # Converting collections only works for `ARRAY`s. (ID=100).
    # When using `DOUBLE` (ID=6), it should raise an Exception.
    with mock.patch.object(
        mocked_connection.client, "sql", return_value=response
    ):
        cursor.execute("")
        with pytest.raises(ValueError) as e:
            cursor.fetchone()
            assert e.exception.args == (
                "Data type 6 is not implemented as collection type"
            )


def test_execute_array_with_converter_unknown_outer_type(mocked_connection):
    """
    Verify an unknown outer type in a collection definition still raises.
    """
    converter = DefaultTypeConverter()
    cursor = mocked_connection.cursor(converter=converter)
    response = {
        "col_types": [[999, 5]],
        "cols": ["address"],
        "rows": [[["10.10.10.1"]]],
        "rowcount": 1,
        "duration": 123,
    }
    with mock.patch.object(
        mocked_connection.client, "sql", return_value=response
    ):
        cursor.execute("")
        with pytest.raises(
            ValueError,
            match="Data type 999 is not implemented as collection type",
        ):
            cursor.fetchone()


def test_execute_nested_array_with_converter(mocked_connection):
    converter = DefaultTypeConverter()
    cursor = mocked_connection.cursor(converter=converter)
    response = {
        "col_types": [4, [100, [100, 5]]],
        "cols": ["name", "address_buckets"],
        "rows": [
            [
                "foo",
                [
                    ["10.10.10.1", "10.10.10.2"],
                    ["10.10.10.3"],
                    [],
                    None,
                ],
            ]
        ],
        "rowcount": 1,
        "duration": 123,
    }

    with mock.patch.object(
        mocked_connection.client, "sql", return_value=response
    ):
        cursor.execute("")
        result = cursor.fetchone()
        assert result == [
            "foo",
            [
                [IPv4Address("10.10.10.1"), IPv4Address("10.10.10.2")],
                [IPv4Address("10.10.10.3")],
                [],
                None,
            ],
        ]


def test_executemany_with_converter(mocked_connection):
    converter = DefaultTypeConverter()
    cursor = mocked_connection.cursor(converter=converter)
    response = {
        "col_types": [4, 5],
        "cols": ["name", "address"],
        "rows": [["foo", "10.10.10.1"]],
        "rowcount": 1,
        "duration": 123,
    }
    with mock.patch.object(
        mocked_connection.client, "sql", return_value=response
    ):
        cursor.executemany("", [])
        result = cursor.fetchall()

        # ``executemany()`` is not intended to be used with statements
        # returning result sets. The result will always be empty.
        assert result == []


def test_execute_with_timezone(mocked_connection):
    # Create a `Cursor` object with `time_zone`.
    tz_mst = datetime.timezone(datetime.timedelta(hours=7), name="MST")
    cursor = mocked_connection.cursor(time_zone=tz_mst)

    # Make up a response using CrateDB data type `TIMESTAMP`.
    response = {
        "col_types": [4, 11],
        "cols": ["name", "timestamp"],
        "rows": [
            ["foo", 1658167836758],
            [None, None],
        ],
    }
    with mock.patch.object(
        mocked_connection.client, "sql", return_value=response
    ):
        # Run execution and verify the returned `datetime` object is
        # timezone-aware, using the designated timezone object.
        cursor.execute("")
        result = cursor.fetchall()
        assert result == [
            [
                "foo",
                datetime.datetime(
                    2022,
                    7,
                    19,
                    1,
                    10,
                    36,
                    758000,
                    tzinfo=datetime.timezone(
                        datetime.timedelta(seconds=25200), "MST"
                    ),
                ),
            ],
            [
                None,
                None,
            ],
        ]

        assert result[0][1].tzname() == "MST"

        # Change timezone and verify the returned `datetime` object is using it.
        cursor.time_zone = datetime.timezone.utc
        cursor.execute("")
        result = cursor.fetchall()
        assert result == [
            [
                "foo",
                datetime.datetime(
                    2022,
                    7,
                    18,
                    18,
                    10,
                    36,
                    758000,
                    tzinfo=datetime.timezone.utc,
                ),
            ],
            [
                None,
                None,
            ],
        ]

        assert result[0][1].tzname() == "UTC"


def test_execute_with_named_params(mocked_connection):
    """
    Verify that named %(name)s parameters are converted to positional ? markers
    and the values are passed as an ordered list.
    """
    cursor = mocked_connection.cursor()
    cursor.execute(
        "SELECT * FROM t WHERE a = %(a)s AND b = %(b)s",
        {"a": 1, "b": 2},
    )
    mocked_connection.client.sql.assert_called_once_with(
        "SELECT * FROM t WHERE a = $1 AND b = $2", [1, 2], None
    )


def test_execute_with_named_params_repeated(mocked_connection):
    """
    Verify that a parameter name used multiple times in the SQL is resolved
    correctly each time it appears.
    """
    cursor = mocked_connection.cursor()
    cursor.execute("SELECT %(x)s, %(x)s", {"x": 42})
    mocked_connection.client.sql.assert_called_once_with(
        "SELECT $1, $1", [42], None
    )


def test_execute_with_named_params_missing(mocked_connection):
    """
    Verify that a ProgrammingError is raised when a placeholder name is absent
    from the parameters dict, and that the client is never called.
    """
    cursor = mocked_connection.cursor()
    with pytest.raises(ProgrammingError, match="Named parameter 'z' not found"):
        cursor.execute("SELECT %(z)s", {"a": 1})
    mocked_connection.client.sql.assert_not_called()


def test_execute_with_named_params_non_identifier_keys(mocked_connection):
    """
    Verify that %(name)s placeholders whose name contains characters outside
    [a-zA-Z0-9_] are still converted to positional $N markers.

    """
    cursor = mocked_connection.cursor()

    cursor.execute(
        "UPDATE characters SET data['x'] = %(data['x'])s WHERE name = %(name)s",
        {"data['x']": 42, "name": "Berlin"},
    )
    sql, args, _ = mocked_connection.client.sql.call_args[0]
    assert "%" not in sql
    assert sql == "UPDATE characters SET data['x'] = $1 WHERE name = $2"
    assert args == [42, "Berlin"]


@pytest.mark.parametrize(
    "sql, parameters, expected_sql, expected_args",
    [
        ("SELECT 'a%%', %(a)s", {"a": 1}, "SELECT 'a%', $1", [1]),
        ("SELECT 7 %% 3", {}, "SELECT 7 % 3", []),
        ("SELECT '%%(a)s', %(a)s", {"a": 1}, "SELECT '%(a)s', $1", [1]),
        ("SELECT '%%%%', %(a)s", {"a": 1}, "SELECT '%%', $1", [1]),
        ("SELECT 7 % 3, %(a)s", {"a": 1}, "SELECT 7 % 3, $1", [1]),
    ],
)
def test_execute_with_named_params_unescapes_percent(
    mocked_connection, sql, parameters, expected_sql, expected_args
):
    """
    A doubled percent sign is one percent sign when named parameters are
    passed, an empty dict included, and a lone percent sign stays as it is.
    """
    cursor = mocked_connection.cursor()
    cursor.execute(sql, parameters)
    mocked_connection.client.sql.assert_called_once_with(
        expected_sql, expected_args, None
    )


@pytest.mark.parametrize(
    "sql, parameters, bulk_parameters",
    [
        ("SELECT 'a%%'", None, None),
        ("SELECT 'a%%' WHERE x = ?", [1], None),
        ("INSERT INTO t (a) VALUES (?) -- 100%%", None, [[1]]),
    ],
)
def test_execute_without_named_params_keeps_doubled_percent(
    mocked_connection, sql, parameters, bulk_parameters
):
    """
    A doubled percent sign is sent unchanged when no named parameters are
    involved.
    """
    cursor = mocked_connection.cursor()
    cursor.execute(sql, parameters, bulk_parameters)
    mocked_connection.client.sql.assert_called_once_with(
        sql, parameters, bulk_parameters
    )


def test_execute_with_named_bulk_rows_unescapes_percent(mocked_connection):
    """
    A doubled percent sign is one percent sign when bulk_parameters are
    positional rows and the SQL has named placeholders.
    """
    cursor = mocked_connection.cursor()
    cursor.execute(
        "INSERT INTO t (a) VALUES (%(a)s) -- 100%%",
        bulk_parameters=[[1], [2]],
    )
    mocked_connection.client.sql.assert_called_once_with(
        "INSERT INTO t (a) VALUES ($1) -- 100%", None, [[1], [2]]
    )


def test_executemany_with_named_params_unescapes_percent(
    mocked_connection,
):
    """
    A doubled percent sign is unescaped exactly once when executemany() gets
    dict rows, and an escaped placeholder stays literal text.
    """
    response = {
        "col_types": [],
        "cols": [],
        "duration": 123,
        "results": [{"rowcount": 1}, {"rowcount": 1}],
    }
    with mock.patch.object(
        mocked_connection.client, "sql", return_value=response
    ):
        cursor = mocked_connection.cursor()
        cursor.executemany(
            "INSERT INTO t (a, b) VALUES (%(a)s, '100%%%%(a)s')",
            [{"a": 1}, {"a": 2}],
        )
        sql, _params, bulk_args = mocked_connection.client.sql.call_args[0]
        assert sql == "INSERT INTO t (a, b) VALUES ($1, '100%%(a)s')"
        assert bulk_args == [[1], [2]]


def test_cursor_close(mocked_connection):
    """
    Verify that a cursor is not closed if not specifically closed.
    """

    cursor = mocked_connection.cursor()
    cursor.execute("")
    assert cursor._closed is False

    cursor.close()

    assert cursor._closed is True
    assert not cursor._result
    assert cursor.duration == -1

    with pytest.raises(ProgrammingError, match="Connection closed"):
        mocked_connection.close()
        cursor.execute("")


def test_cursor_closes_access(mocked_connection):
    """
    Verify that a cursor cannot be used once it is closed.
    """

    cursor = mocked_connection.cursor()
    cursor.execute("")

    cursor.close()

    with pytest.raises(ProgrammingError):
        cursor.execute("s")
