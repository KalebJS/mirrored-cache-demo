#!/bin/bash
set -e

echo "================================================"
echo "  Mirrored DB Cache Demo"
echo "================================================"
echo

# Check if server is running
if ! curl -s http://localhost:8001/cache/status > /dev/null 2>&1; then
    echo "❌ Server is not running. Please start it first:"
    echo "   uvicorn app.main:app --host 127.0.0.1 --port 8001"
    exit 1
fi

echo "✓ Server is running"
echo

echo "1️⃣  Initial cache status:"
echo "---"
curl -s http://localhost:8001/cache/status | python3 -m json.tool
echo

echo "2️⃣  Create a new product (writes to both remote & local):"
echo "---"
curl -s -X POST http://localhost:8001/products \
  -H "Content-Type: application/json" \
  -d '{"productName": "Demo Product", "unitPrice": 99.99, "unitsInStock": 50}' | python3 -m json.tool
echo

echo "3️⃣  Cache status after write (both should increment):"
echo "---"
curl -s http://localhost:8001/cache/status | python3 -m json.tool
echo

echo "4️⃣  Enable remote-down mode:"
echo "---"
curl -s -X POST "http://localhost:8001/admin/remote-down?down=true" | python3 -m json.tool
echo

echo "5️⃣  Attempt write with remote down (should fail with 503):"
echo "---"
HTTP_CODE=$(curl -s -w "%{http_code}" -o /tmp/demo_response.json -X POST http://localhost:8001/products \
  -H "Content-Type: application/json" \
  -d '{"productName": "Should Fail", "unitPrice": 25.00}')
cat /tmp/demo_response.json | python3 -m json.tool
echo "HTTP Status: $HTTP_CODE"
echo

echo "6️⃣  Cache status (local should remain unchanged):"
echo "---"
curl -s http://localhost:8001/cache/status | python3 -m json.tool
echo

echo "7️⃣  Disable remote-down mode:"
echo "---"
curl -s -X POST "http://localhost:8001/admin/remote-down?down=false" | python3 -m json.tool
echo

echo "================================================"
echo "  Demo Complete! ✓"
echo "================================================"
echo
echo "Key takeaway: When remote fails, local cache is NOT updated,"
echo "ensuring the cache never contains data not in the remote DB."
