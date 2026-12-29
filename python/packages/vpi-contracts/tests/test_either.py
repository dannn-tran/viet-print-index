import unittest

from vpi_contracts import Either, Err, Ok, traverse


class EitherTests(unittest.TestCase):
    def test_err_and_ok_are_distinct_variants__then_match_by_type(self) -> None:
        result: Either[str, int] = Err("bad record")
        match result:
            case Err(error):
                observed = error
            case Ok(value):
                observed = str(value)

        self.assertEqual(observed, "bad record")
        self.assertEqual(Ok(42).value, 42)

    def test_map_on_either__then_transforms_only_the_success_value(self) -> None:
        result: Either[str, int] = Ok(42)

        self.assertEqual(result.map(str), Ok("42"))
        self.assertEqual(Err("bad record").map(str), Err("bad record"))

    def test_traverse_has_error__then_stops_at_first_error(self) -> None:
        values_seen: list[int] = []

        def parse(value: int) -> Either[str, int]:
            values_seen.append(value)
            if value == 2:
                return Err("invalid")
            return Ok(value * 10)

        result = traverse((1, 2, 3), parse)

        self.assertEqual(result, Err("invalid"))
        self.assertEqual(values_seen, [1, 2])

    def test_traverse_succeeds__then_preserves_order(self) -> None:
        result = traverse((3, 1, 2), lambda value: Ok(value * 10))

        self.assertEqual(result, Ok((30, 10, 20)))
