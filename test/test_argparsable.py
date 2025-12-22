import argparse
import dataclasses
import enum
import typing
import unittest

import argparsable


class ClosedChoice(enum.Enum):
    QWERTY = enum.auto()
    AZERTY = enum.auto()
    DVORAK = enum.auto()


@dataclasses.dataclass()
class Nested(argparsable.Command):
    METAVAR = 'nest'

    c: int
    d: int = dataclasses.field(default=2)
    e: int = dataclasses.field(init=False, default=3)


@dataclasses.dataclass()
class CommandA(argparsable.Command):
    """ the command A help text """
    METAVAR = 'cmda'

    a: int
    b: int = dataclasses.field(default=1)
    nested: typing.Optional[Nested] = dataclasses.field(default=None)


@dataclasses.dataclass()
class CommandB(argparsable.Command):
    """ the command B help text """
    METAVAR = 'cmdb'

    a: int
    b: int = dataclasses.field(default=1)


@dataclasses.dataclass()
class Example(argparsable.Command):
    """ the command overall help text """
    a: int | float = argparsable.arg(doc='a desc')
    b_as: tuple[str, str, int]

    # here the field name is ignored in the interface
    command: typing.Union[CommandA, CommandB] = argparsable.arg(doc='command desc')

    # optional flags
    c: bool = argparsable.arg(doc='c desc', default=True)
    ch: ClosedChoice = argparsable.arg(doc='choice desc', default=ClosedChoice.QWERTY)
    es: set[int] = argparsable.arg(doc='es desc', default_factory=set)
    a2: tuple[int, float] = argparsable.arg(doc='a2 desc', default_factory=lambda: (10, 20))


class ParsingTestCase(unittest.TestCase):
    def testSimple(self):
        self.assertEqual(
            Example.parse_args('1 a b 0 cmda 100'.split(' ')),
            Example(1, ('a', 'b', 0), command=CommandA(100))
        )

    def testNestedCommands(self):
        self.assertEqual(
            Example.parse_args("1.0 a b 0 cmda 100 nest 200".split(' ')),
            Example(1.0, ('a', 'b', 0), command=CommandA(100, nested=Nested(200)))
        )

    def testNestedCommandFlag(self):
        self.assertEqual(
            Example.parse_args('1 a b 0 cmda 100 nest --d 200 300'.split(' ')),
            Example(1.0, ('a', 'b', 0), command=CommandA(100, nested=Nested(300, d=200)))
        )

    def testNargsFlags(self):
        self.assertEqual(
            Example.parse_args('--a2 200 1.0 --es 3 4 -- 1 a b 0 cmda 987'.split(' ')),
            Example(1, ('a', 'b', 0), command=CommandA(987), a2=(200, 1.0), es={3, 4})
        )

    def testEnumFlag(self):
        self.assertEqual(
            Example.parse_args('--ch AZERTY 0 b0 b1 12 cmda --b 123 908 nest 12'.split(' ')),
            Example(0, ('b0', 'b1', 12), command=CommandA(908, b=123, nested=Nested(12)), ch=ClosedChoice.AZERTY)
        )

    def testInvalidEnum(self):
        self.assertRaises(
            argparse.ArgumentError,
            lambda: Example.parse_args('--ch AZERT 0 b0 b1 12 cmda 908'.split(' '), exit_on_error=False)
        )

    def testMissingArgument(self):
        self.assertRaises(
            argparse.ArgumentError,
            lambda: Example.parse_args('0 b0 b1 12 cmda '.split(' '), exit_on_error=False)
        )


if __name__ == '__main__':
    unittest.main()
