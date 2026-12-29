"""Generic result variants for operations that can fail per item."""

from collections.abc import Callable, Iterable
from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Generic, Never, TypeVar, override

E_co = TypeVar("E_co", covariant=True)
A_co = TypeVar("A_co", covariant=True)


class Either(ABC, Generic[E_co, A_co]):
    """A success value or an error, with operations available on both variants."""

    @abstractmethod
    def map[B](self, transform: Callable[[A_co], B]) -> Either[E_co, B]:
        """Transform the success value, preserving any error."""
        ...


@dataclass(frozen=True)
class Err(Either[E_co, Never], Generic[E_co]):
    error: E_co

    @override
    def map[B](self, transform: Callable[[Never], B]) -> Either[E_co, B]:
        return self


@dataclass(frozen=True)
class Ok(Either[Never, A_co], Generic[A_co]):
    value: A_co

    @override
    def map[B](self, transform: Callable[[A_co], B]) -> Either[Never, B]:
        return Ok(transform(self.value))


def traverse[A, E, B](
    values: Iterable[A], transform: Callable[[A], Either[E, B]]
) -> Either[E, tuple[B, ...]]:
    """Transform values in order, returning the first error or all successes.

    Iteration stops at the first ``Err``. The transform's exceptions propagate.
    """
    results: list[B] = []
    for value in values:
        match transform(value):
            case Err(error):
                return Err(error)
            case Ok(result):
                results.append(result)
            case _:
                raise TypeError("Unsupported Either implementation")
    return Ok(tuple(results))
