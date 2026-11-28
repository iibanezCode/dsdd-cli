# What a module is

Shared rule of the quality plugin: the `specs` skill applies it when it proposes the modules of an existing product from its code, and `propose` when it proposes the modules of a new product from the client's requirements (design notes §15.8, R60).

- **A functional area the client recognises** (a menu option, a business process), with its own entities and flows, across repos. Never a technical layer, a screen or a repo.
- **Orientative size:** 3–15 requirements, 10–60 cases; `validate` warns above them. Bigger, in a new product → split by sub-process; in an existing one the file stays and the work is split (the grill reads by index and ID, the drafter and the verifier go by groups, R82). Smaller → join a neighbour unless it has its own domain (authentication always stands alone).
- **Cross-cutting behaviour** with its own visible rules (session, roles, notifications, language) is a module; product-wide rules go to one `GEN` module.
- **Prefix:** 2–6 uppercase letters, stable, never reused; one language criterion per product.
- **The proposal is one table**, then the doubtful borders are asked one by one:

  | Prefix | Module (client's language) | Includes (entry points or behaviours, entities) | Repos · platforms | Size | Order |
  |---|---|---|---|---|---|

- When approved, the modules go to `product.yaml` → `modules` (data model §4.1).
