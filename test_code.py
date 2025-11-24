from code_interpreter import execute_custom_code

test_code = '''
import json
test_data = {"test": "a" * 1000}
with open('output.json', 'w') as f:
    json.dump(test_data, f)
print("Wrote test file")
'''

result = execute_custom_code(test_code)
print(result)