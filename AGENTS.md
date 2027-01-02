# Principles for readable, consistent, testable Python

Use these principles before adding or refactoring code. The aim is not maximal
abstraction or maximal functional style: it is code whose responsibilities,
control flow, interfaces, effects, and failure modes are evident to a reader.

## Start with boundaries and ownership

- Give every policy one owner. If a rule can be applied in several layers
  (batch limits, retries, validation, formatting, deduplication), state which
  layer owns it and apply it there once.
- Acquire a resource at the narrowest boundary that needs it. Open files,
  database connections, network clients, worker pools, and locks explicitly;
  close them in the same scope with a context manager or `try`/`finally`.
- Let the owner of a resource own its lifetime. Do not create a client merely
  because a deeper function *might* use it.
- Keep presentation at the outermost boundary. Library and workflow functions
  return typed values; CLI/UI code formats, prints, or displays them.

## Separate reusable capabilities from application workflows

- A capability package owns a focused operation and the resources required to
  perform it. An application workflow owns selection, ordering, output naming,
  destination paths, publishing, and coordination between capabilities.
- Keep workflow jobs out of reusable capability packages. A filesystem job
  that walks a configured root and decides where results go belongs to the
  application layer, even when it calls a package named for that capability.
- Keep capability outputs semantic. A renderer should report page data or
  indices; a workflow should choose filenames and destinations unless naming
  is an invariant of the rendered format itself.
- Make expensive resources incremental where practical. Prefer file-backed
  input APIs and page/item-at-a-time processing over loading an entire source
  and retaining every generated result. Keep the resource lifetime explicit
  and release each result before requesting the next one where possible.

## Model valid states and variants explicitly

- Prefer immutable `@dataclass(frozen=True)` values for stable domain data.
- When inputs have distinct shapes or behaviour, use a discriminated union of
  dataclasses rather than one “god config” with a string `type` plus many
  optional fields. Parse untyped input into one validated variant at the edge.
- Match on the variant object—not repeated string tags—at the behaviour
  boundary. Keep decoding of external tags and dispatch of runtime behaviour
  separate, but centralize each in one clear place.
- Make invalid states unrepresentable when practical. If a variant requires a
  URL, date range, or credential, its constructor should require it rather
  than relying on downstream `assert`s or fallback defaults.
- Keep JSON, TOML, HTTP payloads, and database rows at persistence/I/O edges.
  Convert them to typed values before business logic consumes them.

## Choose functions, objects, and factories deliberately

- Use a function for a stateless transformation with explicit inputs and
  output. Prefer a pure function when it can express the work directly.
- Use an object when it represents a domain value, owns mutable state, groups
  a coherent capability, or owns a resource/lifecycle. Do not introduce a
  class just to namespace one function.
- Do not pass bare `Callable`s as ad-hoc dependency injection through a call
  graph. A callback is appropriate for a small local algorithm hook; a named
  object is clearer when the dependency has state, multiple operations,
  configuration, or a lifetime.
- Use a factory when construction depends on a validated variant or when it
  selects among interchangeable implementations. The factory should return a
  common protocol/interface and should create only the dependencies required
  by the chosen implementation.
- Match a discriminated union once in the factory, construct the selected
  implementation there, and let that implementation run directly. Do not
  first categorize variants (for example, “HTTP” versus “static”) and then
  match the same variant again inside a generic implementation.
- Keep factory selection comparable: implementations should expose the same
  primary method and follow one naming grammar. Put shared lifecycle handling
  at the factory/context-manager boundary, not in callers.
- Use an `ABC` for a closed, factory-owned family with a lifecycle or a runtime
  contract that implementations must satisfy. Use `Protocol` for an open
  boundary where independently defined or third-party implementations should
  participate structurally. Keep concrete implementation details internal.

## Apply the boundary decisions consistently

The following trade-offs summarize recurring design reviews. They are decision
rules, not requirements to maximize abstraction.

- **One owner per policy.** Keeping retries, decoding, deduplication, limits,
  and validation in one layer prevents contradictory behaviour and makes a
  change local. The cost is that a boundary may need a small explicit
  parameter or context; accept that cost instead of duplicating the policy.
- **A service owns the state it needs.** A service object is clearer when it
  represents one command, retains its stable dependencies, and exposes one
  operation such as `execute`. Passing a state/config pair through every
  helper obscures ownership. Do not turn every function into a method merely
  to avoid an argument: pure transformations should remain functions.
- **Factories own variant dispatch and resource creation.** Matching a closed
  source/target variant once keeps implementations comparable and prevents
  repeated discriminator branches. The trade-off is that adding a variant
  requires changing the factory and its contract; that is desirable for a
  closed family and should be covered by a dispatch test.
- **Keep event persistence, projection, and workflows distinct.** An event
  store persists and replays records; an application-state object owns the
  store and applies records to its projection; services perform domain work
  through that state. This keeps JSONL, replay, and configuration binding out
  of callers, while still making event effects explicit.
- **Use explicit resource lifetimes and named capabilities.** A factory or
  context manager should create and close HTTP, storage, and worker resources
  at the narrowest workflow boundary. A small named capability object is
  preferable to a chain of ad-hoc callbacks when a dependency has state or a
  lifetime. The trade-off is a little construction ceremony; hidden clients,
  locks, and patches cost more in long-lived code.
- **Partition work before adding coordination.** An orchestrator should assign
  each item once and workers should return outcomes; locks should protect
  shared persistence, not act as an implicit task queue. This improves
  restartability and observability. Use a lock when a shared external store
  truly requires atomicity, and document the process-boundary assumption.
- **Keep configuration for user policy, not implementation trivia.** Parse
  TOML/JSON once into typed variants. Put a source invariant in its adapter or
  a per-call argument; put a user-tunable policy in configuration. This avoids
  a “god config”, but hardcoded invariants must have a clear owner and a test.
- **Prefer direct, linear Python over decorative functional style.** A loop,
  one comprehension, or one generator is usually clearer than composing
  `map`, `filter`, `partial`, and nested comprehensions. Functional style is
  valuable for pure transformations; it is not a reason to hide effects or
  introduce a class/callback with no independent responsibility.
- **Treat names and visibility as contracts.** Action methods use verbs and
  describe effects (`fetch`, `normalize`, `check_status`); values use nouns.
  Comparable implementations use comparable names. Keep persistence details
  such as `jsonl` out of domain names, and make helpers private unless callers
  need their semantics. Do not make a method private solely to reduce its
  line count; scope follows the public contract.
- **Make invalid states and failure semantics visible.** Immutable records,
  discriminated variants, named result records, explicit retry classes, and
  early boundary validation make failures diagnosable. The cost is more types
  and validation code; that is justified at I/O and persistence boundaries,
  not for every local variable.

## Make control flow linear and unsurprising

- Prefer guard clauses and inverted conditions to reduce indentation.
- A helper earns its existence when it names a reusable domain operation,
  isolates a meaningful I/O boundary, or makes a long function genuinely
  easier to read. Inline one-use plumbing and needless forwarding methods.
- Prefer one clear Python idiom per transformation: a direct loop, one
  generator expression, or one comprehension. Do not combine `map`, `filter`,
  `partial`, generators, and comprehensions merely to look functional.
- Use `match` for a closed set of meaningful variants. Avoid long `if`/`elif`
  chains over discriminator strings and avoid duplicating the same dispatch in
  multiple modules.
- Avoid boolean flag bundles and positional tuple returns. Use named arguments
  for optional behaviour and named result dataclasses for multi-field results.
- Name values by what they represent, not how they happen to be implemented.
  Comparable functions should use comparable names that describe their output
  and source of input.

## Separate pure logic from effects

- Keep selection, parsing, validation, and transformation as pure as possible.
  Make HTTP, filesystem, database, queue, clock, randomness, logging, and
  mutation visible at an execution boundary.
- Put the seam at the owner of the effect. The component that creates a
  resource owns its lifetime; the component that applies retry, timeout,
  pacing, or restart policy owns those semantics.
- Pass a small named capability when a caller needs to configure or share an
  effectful dependency, or when another implementation should satisfy the
  boundary. Use a `Protocol` for an open structural boundary. Expose only the
  operations the consumer needs; keep resource creation and cleanup with the
  owner.
- Keep a generic transport protocol focused on transport. Add a
  source-specific client protocol when an integration has related operations
  or source-specific URL, query, or decoding rules that deserve one owner.
  Expose those operations by their meaning (for example,
  `fetch_catalogue_html(title_id)`) and implement the client over the generic
  transport. Do not add a forwarding client that only renames one transport
  call.
- In free-function APIs, put operation inputs before injected capabilities.
  Make clients and other effectful dependencies keyword-only, after the task
  inputs, so calls distinguish the work being requested from how it executes.
  Keep operation options such as destinations and language hints as explicit
  inputs; they are not client configuration.
- Do not add a `Protocol` solely to make a short-lived internal effect
  mockable. If the operation owns that resource and callers do not need to
  configure or share it, acquire and close it in the operation and test at its
  actual external I/O boundary.
- Group a stage's stable external dependencies into a small immutable context
  only when passing them individually obscures the operation. Do not use a
  context object as a miscellaneous dependency bag.
- Do not hide effects in convenience helpers whose names sound pure. A caller
  should be able to tell when an operation reads, writes, submits, deletes, or
  makes a network request.

## Handle errors as part of the interface

- Validate external input early and produce errors that identify the bad field,
  value, and source where safe to do so.
- Catch only errors the layer can actually handle. Unexpected programming,
  schema, and configuration errors should surface; do not silently convert
  them into retries or empty results.
- Classify retryable failures explicitly. Retry only known transient failures,
  with bounded attempts, backoff, and a documented restart/idempotency model.
- Log malformed external records or anomalous state at the parsing boundary
  when they may be systematic. Log concise, actionable context; avoid noisy
  per-item stack traces for expected bad input.

## Design and test contracts

- Document public semantics that are easy to misplace: ordering, limits,
  deduplication, pagination, retries, resource ownership, and idempotency.
- Name Python test methods in snake_case and keep the standard `test_` prefix.
  For scenario/outcome names, use
  `test_<scenario>__then_<outcome>`; the test class should identify the
  system under test so each method does not repeat the function name.
- Add a regression test whenever a boundary changes. Test the contract rather
  than private implementation details: variant dispatch, resource creation and
  cleanup, malformed input, retry classification, restart behaviour, and
  ordering are valuable examples.
- Prefer fakes that implement a small protocol over patches of deep internal
  functions. Patch only at true external boundaries.
- Test at the effect owner's boundary. Test pure transformations directly;
  test consumers with a small fake implementing their protocol; test an I/O
  adapter or client with a fake transport or a patch of the actual external
  function (for example, `urllib.request.urlopen`). Check request construction,
  decoding, errors, cleanup, and retries in the layer that owns them. Use a
  local server or temporary resource when the concrete client itself needs an
  integration test; avoid live services in routine unit tests.
- For a source-specific client, test its consumer through the source protocol
  using operation inputs and returned values. Test the concrete adapter
  separately through the generic transport, asserting exact URLs and query
  parameters, decoding, and error propagation. These tests should not depend on
  request call order unless call order is part of the public contract.
- Keep tests deterministic: inject or control clocks, randomness, I/O, and
  concurrency at their boundaries.

## Maintain a coherent codebase

- Before editing, inspect neighbouring code and established conventions. Do
  not introduce a second naming, error, iteration, or dependency style without
  a deliberate migration plan.
- During an architectural redesign, treat existing module layouts and CLI
  commands as current implementation details until their target responsibilities
  and user-facing workflows have been agreed.
- Refactor coherently: update callers, tests, documentation, and terminology
  in the same change. Remove superseded compatibility code unless it is a
  documented public requirement.
- Keep commits narrow and independently verifiable. Run the formatter/linter,
  relevant tests, and a whitespace diff check before committing.
