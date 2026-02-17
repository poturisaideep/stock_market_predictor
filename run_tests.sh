#!/bin/bash

# Install test dependencies if missing
pip install pytest pytest-cov pytest-mock > /dev/null 2>&1

echo "🚀 Running Automated Test Suite..."
echo "=================================="

# Run tests with coverage
pytest tests/ --cov=. --cov-report=term-missing --cov-report=html

RET_CODE=$?

if [ $RET_CODE -eq 0 ]; then
    echo "✅ All tests passed successfully!"
else
    echo "❌ Tests failed!"
fi

exit $RET_CODE
