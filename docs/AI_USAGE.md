# AI Usage

## 1. AI Tools

We used ChatGPT to help write the grammar (CFG) using Lark. It also supported implementation, testing, and documentation.

## 2. Helpful Example

ChatGPT helped us define grammar rules for complex USDA syntax. It also helped us check whether our implementation met the project requirements.

## 3. Incorrect Example

The AST output failed when the input contained certain Unicode characters. We fixed this by escaping those characters when printing the AST and added a regression test.

## 4. Testing

We used fixed and automatically generated test cases with AI assistance. The tests check valid and invalid inputs, outputs, error messages, and exit codes. We reran the tests after making changes.

## 5. Explainable Files

Files selected for review before the demo:

- `src/lexer.py`
- `src/codegen.py`
