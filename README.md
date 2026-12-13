## AI Tools and Development Assistance

- **AI tool:** Claude (Anthropic).
- **Purpose:** Architecture planning, code assistance, test-case generation,
  debugging, refactoring, and documentation.
- **How it was used:** Claude generated code and suggested test cases. All
  generated code and tests were reviewed, executed, and verified during
  development; not every suggestion was accepted as-is.
- **TDD:** Development followed Test-Driven Development. Tests were written
  before the corresponding functionality, run to confirm they failed (red),
  and then the minimum implementation was added to make them pass (green),
  followed by refactoring.