# Stage 1 extraction rules (structural layer)

Stage 1 produces the eligible class nodes and the directed direct-call sites from which the
structural raw layer `c_ij` is counted in Stage 3.

## Eligible production classes

A type is an eligible node when it is a class (not interface, not record struct) with source
declarations in the root project or a referenced production project, and is not excluded:

| Exclusion | Rule |
|---|---|
| interface | `TypeKind.Interface` |
| recordStruct | record structs |
| testProject | project name contains `Tests`, or its csproj references `Microsoft.NET.Test.Sdk` |
| generated | `[GeneratedCode]`/`[DebuggerNonUserCode]`, or declaration in `*.g.cs`, `*.designer.cs`, `*.generated.cs`, `AssemblyInfo.cs` |
| external | no source declarations (metadata-only types) |
| migrations | EF Core `Migration` subclasses |
| startupSeeding | any declaration in a file named exactly `Program.cs` or `Startup.cs` (case-insensitive) |

There is **no name-only exclusion**: classes merely *named* `Program` or `Startup` are ordinary
nodes when declared in other files; the `startupSeeding` rule (approved in
`protocol/source-exclusions.json`, enforced since the 2026-12-28 Stage 5C follow-up) matches
declaration **file names** only. Partial classes merge all declarations into one node — and are
excluded wholesale when any declaration lies in an entry-point file.

## Class identity (multi-project)

`ClassId = <ProjectName>|<FullyQualifiedSymbol>` of the **owning** project. Resolution of a
compile-time target type to a production class uses, in order:

1. exact Roslyn symbol equality (same compilation);
2. a unique fully-qualified-name + assembly-name match (cross-compilation: a metadata symbol in
   the referencing project versus the source symbol in the owning project);
3. otherwise unresolved — ambiguity is never guessed.

Referenced production projects are loaded **from source**
(`LoadMetadataForReferencedProjects = false`), so extraction gives the same result before and
after a build. Generic types resolve to their generic definition for identity.

## Direct call sites

Recorded per site with a globally sequential `site-NNNN` id after deterministic ordering
(file, span, caller, target, kind, method):

- **invoke** — method invocations, resolved to the compile-time target symbol. Virtual dispatch
  preserves the base-versus-override distinction of the compile-time declaration.
- **ctor** — object creations (`new T(...)`, including argument-less).
- **propget / propset** — property reads/writes. Compound assignment (`x.P += v`) and `++`/`--`
  emit both a get and a set; `??=` emits get + set (documented approximation).
- Sites are walked in method bodies, constructors (including `: this(...)` / `: base(...)`
  initializers), property accessors, expression-bodied members, and field/auto-property
  initializers.

Interface-typed calls are not direct class edges: they are recorded in `unresolved.jsonl` with
reason `interface` (or the legacy heuristic reason `sender` for `Send` on a `*Sender*` interface,
kept for continuity with the Stage 1 record — mediator/interface calls stay outside G0).
Unresolvable/external targets use reason `externalTarget`. Self-calls are preserved as sites
(Stage 3 excludes them from `c_ij`). User-defined operator invocations and delegate `Invoke`
targets are not recorded (known limitation).

## Errors and exclusions are evidence

- Compile errors in production projects are counted (`compileErrors`) and flagged
  (`Notes = "incompleteBuild"`); extraction still writes its outputs.
- A missing `--root` project in a solution is a hard error (nonzero exit, lists available projects).
- Output directories must be empty/nonexistent; previous evidence is never overwritten.
- Every physical line of a `.jsonl` file is one complete JSON object (compact serialization);
  `manifest.json` is pretty-printed but a single readable JSON document.
