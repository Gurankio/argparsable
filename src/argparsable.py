import argparse
import dataclasses
import enum
import functools
import sys
import typing
import warnings


def arg[T](
        *,
        default: T | None = None,
        default_factory: typing.Callable[[], T] | None = None,
        init: bool = True,
        repr: bool = True,
        hash: bool = None,
        compare: bool = True,
        metadata: dict | None = None,
        kw_only: bool | None = None,
        doc: str | None = None,
        default_factory_metavalue: str | None = None
):
    metadata = metadata or {}
    metadata['default_factory_metavalue'] = default_factory_metavalue

    if sys.version_info >= (3, 14):
        return dataclasses.field(default=default or dataclasses.MISSING,
                                 default_factory=default_factory or dataclasses.MISSING,
                                 init=init, repr=repr, hash=hash,
                                 compare=compare, metadata=metadata, kw_only=kw_only, doc=doc)
    else:
        metadata['doc'] = doc
        return dataclasses.field(default=default or dataclasses.MISSING,
                                 default_factory=default_factory or dataclasses.MISSING,
                                 init=init, repr=repr, hash=hash,
                                 compare=compare, metadata=metadata, kw_only=kw_only)


def _field_doc(field: dataclasses.Field) -> str | None:
    if sys.version_info >= (3, 14):
        return field.doc
    else:
        return field.metadata.get('doc', None)


def _field_default_factory_metavalue(field: dataclasses.Field) -> str | None:
    return field.metadata.get('default_factory_metavalue', None)


@dataclasses.dataclass()
class _DefaultFactoryValue:
    f: dataclasses.Field

    def __str__(self):
        return _field_default_factory_metavalue(self.f) or '<generated>'


@dataclasses.dataclass()
class UnionType:
    f: dataclasses.Field

    def __post_init__(self):
        self.__name__ = str(self.f.type).replace(' ', '')

    def __call__(self, value: str):
        for t in typing.get_args(self.f.type):
            # noinspection PyBroadException
            try:
                return t(value)
            except:
                continue
        raise ValueError(f'could not match any of the available types: {self.f.type}')

    def __eq__(self, other):
        return isinstance(other, UnionType) and (self.f.name, self.f.type) == (other.f.name, other.f.type)

    def __hash__(self):
        return hash((self.f.name, self.f.type))


@dataclasses.dataclass()
class TupleType:
    f: dataclasses.Field
    i: int = dataclasses.field(init=False, default=0)

    def __post_init__(self):
        self.__name__ = str(self.f.type).replace(' ', '')

    def __call__(self, value: str):
        value = typing.get_args(self.f.type)[self.i](value)
        self.i += 1
        return value

    def __eq__(self, other):
        return isinstance(other, TupleType) and (self.f.name, self.f.type) == (other.f.name, other.f.type)

    def __hash__(self):
        return hash((self.f.name, self.f.type))


class _FieldKind(enum.Enum):
    BOOLEAN = enum.auto()
    TUPLE = enum.auto()
    SEQUENCE = enum.auto()
    ENUM = enum.auto()
    COMMAND = enum.auto()
    COMMANDS = enum.auto()
    SIMPLE = enum.auto()
    SIMPLE_UNION = enum.auto()

    @classmethod
    def match(cls, field: dataclasses.Field) -> '_FieldKind':
        if field.type is bool:
            return cls.BOOLEAN

        if isinstance(field.type, enum.EnumType):
            return cls.ENUM

        if isinstance(field.type, type) and issubclass(field.type, Command):
            return cls.COMMAND

        origin = typing.get_origin(field.type)

        if origin is tuple:
            return cls.TUPLE

        if origin is list or origin is set:
            return cls.SEQUENCE

        if origin is typing.Union:
            if all((issubclass(x, Command) or x is type(None)) for x in typing.get_args(field.type)):
                return cls.COMMANDS

            return cls.SIMPLE_UNION

        return cls.SIMPLE


def _generate_from_dataclass(parser: argparse.ArgumentParser, clazz, prefix: str):
    for f in dataclasses.fields(clazz):
        if not f.init:
            continue

        add = functools.partial(parser.add_argument, dest=f'{prefix}{f.name}', help=f.doc)

        match (kind := _FieldKind.match(f)):
            case _FieldKind.BOOLEAN:
                if f.default != dataclasses.MISSING:
                    add(f'--{f.name}', default=f.default, action=argparse.BooleanOptionalAction)
                elif f.default_factory != dataclasses.MISSING:
                    add(f'--{f.name}', default=_DefaultFactoryValue(f), action=argparse.BooleanOptionalAction)
                else:
                    warnings.warn(f"a required flag ('--{f.name}') is an anti-pattern")
                    add(f'--{f.name}', required=True, action=argparse.BooleanOptionalAction)

            case _FieldKind.ENUM:
                if f.default != dataclasses.MISSING:
                    add(f'--{f.name}', type=str, choices=[x.name for x in f.type], default=f.default)
                elif f.default_factory != dataclasses.MISSING:
                    add(f'--{f.name}', type=str, choices=[x.name for x in f.type], default=_DefaultFactoryValue(f))
                else:
                    add(metavar=f.name, type=str, choices=[x.name for x in f.type])

            case _FieldKind.TUPLE:
                t = TupleType(f)
                k = len(typing.get_args(f.type))
                if f.default != dataclasses.MISSING:
                    add(f'--{f.name}', type=t, metavar=f'{f.name}:{t.__name__}',
                        nargs=k, default=f.default)
                elif f.default_factory != dataclasses.MISSING:
                    add(f'--{f.name}', type=t, metavar=f'{f.name}:{t.__name__}',
                        nargs=k, default=_DefaultFactoryValue(f))
                else:
                    add(metavar=f'{f.name}:{t.__name__}', type=t, nargs=k)

            case _FieldKind.SEQUENCE:
                t = typing.get_args(f.type)[0]
                if f.default != dataclasses.MISSING:
                    add(f'--{f.name}', type=t, metavar=f'{f.name}:{t.__name__}',
                        nargs='*', default=f.default)
                elif f.default_factory != dataclasses.MISSING:
                    add(f'--{f.name}', type=t, metavar=f'{f.name}:{t.__name__}',
                        nargs='*', default=_DefaultFactoryValue(f))
                else:
                    add(metavar=f'{f.name}:{t.__name__}', type=t, nargs='*')

            case _FieldKind.COMMAND | _FieldKind.COMMANDS:
                optional = f.default != dataclasses.MISSING or f.default_factory != dataclasses.MISSING

                subparsers = parser.add_subparsers(
                    title=f.name, description=f.doc, required=not optional, dest=f'{prefix}{f.name}'
                )
                if optional:
                    if f.default != dataclasses.MISSING:
                        parser.set_defaults(**{f'{prefix}{f.name}': f.default})
                    if f.default_factory != dataclasses.MISSING:
                        parser.set_defaults(**{f'{prefix}{f.name}': f.default_factory()})

                cmap = {}
                for subcommand in (typing.get_args(f.type) if kind.COMMANDS else [f.type]):
                    if subcommand is type(None):
                        continue

                    cmap[subcommand.metavar()] = subcommand

                    subparser = subparsers.add_parser(
                        subcommand.metavar(),
                        help=subcommand.__doc__,
                        formatter_class=parser.formatter_class,
                        fromfile_prefix_chars=parser.fromfile_prefix_chars,
                        add_help=parser.add_help,
                        allow_abbrev=parser.allow_abbrev,
                        suggest_on_error=parser.suggest_on_error,
                        color=parser.color,
                        exit_on_error=parser.exit_on_error
                    )

                    _generate_from_dataclass(subparser, subcommand, f'{prefix}{f.name}#')

                parser.set_defaults(**{f'{prefix}{f.name}$cmap': cmap})

            case _FieldKind.SIMPLE:
                if f.default != dataclasses.MISSING:
                    add(f'--{f.name}', type=f.type, metavar=f'{f.name}:{f.type.__name__}',
                        default=f.default)
                elif f.default_factory != dataclasses.MISSING:
                    add(f'--{f.name}', type=f.type, metavar=f'{f.name}:{f.type.__name__}',
                        default=_DefaultFactoryValue(f))
                else:
                    add(metavar=f'{f.name}:{f.type.__name__}', type=f.type)

            case _FieldKind.SIMPLE_UNION:
                t = UnionType(f)
                if f.default != dataclasses.MISSING:
                    add(f'--{f.name}', type=f, default=f.default)
                elif f.default_factory != dataclasses.MISSING:
                    add(f'--{f.name}', type=f, default=_DefaultFactoryValue(f))
                else:
                    add(metavar=f'{f.name}:{t.__name__}', type=t)


def _into_dataclass(namespace: argparse.Namespace, clazz, prefix: str):
    init_args = {}

    def getvalue(key: str, df):
        v = getattr(namespace, key)
        return df() if isinstance(v, _DefaultFactoryValue) else v

    for f in dataclasses.fields(clazz):
        if not f.init:
            continue

        match _FieldKind.match(f):
            case _FieldKind.SEQUENCE | _FieldKind.TUPLE:
                init_args[f.name] = f.type(getvalue(f'{prefix}{f.name}', f.default_factory))

            case _FieldKind.COMMAND | _FieldKind.COMMANDS:
                cmap = getvalue(f'{prefix}{f.name}$cmap', None)
                value = getvalue(f'{prefix}{f.name}', None)
                if value is None:
                    init_args[f.name] = None
                else:
                    init_args[f.name] = _into_dataclass(namespace, cmap[value], f'{prefix}{f.name}#')

            case _FieldKind.ENUM:
                value = getvalue(f'{prefix}{f.name}', f.default_factory)
                init_args[f.name] = value if isinstance(value, f.type) else f.type[value]

            case _FieldKind.BOOLEAN | _FieldKind.SIMPLE | _FieldKind.SIMPLE_UNION:
                init_args[f.name] = getvalue(f'{prefix}{f.name}', f.default_factory)

    return clazz(**init_args)


class Command:
    def __init__(self):
        super().__init__()
        assert dataclasses.is_dataclass(self)

    METAVAR: str = None

    @classmethod
    def metavar(cls):
        return cls.METAVAR if cls.METAVAR is not None else cls.__name__

    @classmethod
    def parse_args(
            cls,
            args: typing.Sequence[str] = None,
            fromfile_prefix_chars: str = '@',
            exit_on_error: bool = True
    ):
        parser = argparse.ArgumentParser(
            description=cls.__doc__,
            formatter_class=argparse.ArgumentDefaultsHelpFormatter,
            fromfile_prefix_chars=fromfile_prefix_chars,
            add_help=True,
            allow_abbrev=False,
            suggest_on_error=True,
            color=True,
            exit_on_error=exit_on_error
        )
        _generate_from_dataclass(parser, cls, '')
        return _into_dataclass(parser.parse_args(args), cls, '')
