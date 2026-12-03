# HTTP examples

Made by `evidence/make_http_examples.py`, these are real responses from my api on my dev database.

## Products with limit=5

`GET /api/products?limit=5&offset=0` → **HTTP 200**

```json
{
  "response_code": 200,
  "error_response": null,
  "data": [
    {
      "id": 99,
      "name": "Adjustable Blender 98",
      "price": "29.68"
    },
    {
      "id": 21,
      "name": "Adjustable Bottle 20",
      "price": "201.46"
    },
    {
      "id": 81,
      "name": "Adjustable Lamp 80",
      "price": "174.12"
    },
    "... 2 more"
  ],
  "total_size": 100,
  "size": 5,
  "offset": 0,
  "limit": 5
}
```

## Search for lamp, second page of 3

`GET /api/products?q=lamp&limit=3&offset=3` → **HTTP 200**

```json
{
  "response_code": 200,
  "error_response": null,
  "data": [
    {
      "id": 5,
      "name": "Foldable Lamp 4",
      "price": "254.51"
    },
    {
      "id": 11,
      "name": "Premium Lamp 10",
      "price": "10.92"
    },
    {
      "id": 20,
      "name": "Premium Lamp 19",
      "price": "234.80"
    }
  ],
  "total_size": 10,
  "size": 3,
  "offset": 3,
  "limit": 3
}
```

## Offset past the end (empty list, still 200)

`GET /api/products?q=lamp&offset=500` → **HTTP 200**

```json
{
  "response_code": 200,
  "error_response": null,
  "data": [],
  "total_size": 10,
  "size": 0,
  "offset": 500,
  "limit": 100
}
```

## One product (data is a dict)

`GET /api/products/1` → **HTTP 200**

```json
{
  "response_code": 200,
  "error_response": null,
  "data": {
    "id": 1,
    "name": "Wireless Keyboard 0",
    "price": "202.11",
    "times_purchased": 63,
    "stock": 18
  },
  "total_size": 1,
  "size": 1,
  "offset": null,
  "limit": null
}
```

## Product that doesn't exist

`GET /api/products/999999` → **HTTP 404**

```json
{
  "response_code": 404,
  "error_response": {
    "message": "Product 999999 not found"
  },
  "data": null,
  "total_size": null,
  "size": 0,
  "offset": null,
  "limit": null
}
```

## Bad pagination (limit=0)

`GET /api/products?limit=0` → **HTTP 422**

```json
{
  "response_code": 422,
  "error_response": {
    "message": "Invalid request. limit: Input should be greater than or equal to 1",
    "details": [
      {
        "loc": [
          "query",
          "limit"
        ],
        "type": "greater_than_equal",
        "msg": "Input should be greater than or equal to 1"
      }
    ]
  },
  "data": null,
  "total_size": null,
  "size": 0,
  "offset": null,
  "limit": null
}
```

## Create a customer

`POST /api/customers` → **HTTP 201**

Request body:

```json
{
  "first_name": "Harika",
  "last_name": "Demo",
  "email": "a03.demo.757329@example.com",
  "address": "1 Main St",
  "zipcode": "76308",
  "state_code": "TX",
  "card_type": "visa",
  "card_number": "1002340346553179"
}
```

```json
{
  "response_code": 201,
  "error_response": null,
  "data": {
    "id": 505,
    "name": "Harika Demo"
  },
  "total_size": 1,
  "size": 1,
  "offset": null,
  "limit": null
}
```

## Same email again

`POST /api/customers` → **HTTP 409**

Request body:

```json
{
  "first_name": "Harika",
  "last_name": "Demo",
  "email": "a03.demo.757329@example.com",
  "address": "1 Main St",
  "zipcode": "76308",
  "state_code": "TX",
  "card_type": "visa",
  "card_number": "1002340346553179"
}
```

```json
{
  "response_code": 409,
  "error_response": {
    "message": "A customer with email a03.demo.757329@example.com already exists"
  },
  "data": null,
  "total_size": null,
  "size": 0,
  "offset": null,
  "limit": null
}
```

## Bad request body (zipcode)

`POST /api/customers` → **HTTP 422**

Request body:

```json
{
  "first_name": "Harika",
  "last_name": "Demo",
  "email": "new@x.com",
  "address": "1 Main St",
  "zipcode": "abc",
  "state_code": "TX",
  "card_type": "visa",
  "card_number": "1002340346553179"
}
```

```json
{
  "response_code": 422,
  "error_response": {
    "message": "Invalid request. zipcode: String should match pattern '^\\d{5}$'",
    "details": [
      {
        "loc": [
          "body",
          "zipcode"
        ],
        "type": "string_pattern_mismatch",
        "msg": "String should match pattern '^\\d{5}$'"
      }
    ]
  },
  "data": null,
  "total_size": null,
  "size": 0,
  "offset": null,
  "limit": null
}
```
