import psycopg2
import sys

try:
    conn = psycopg2.connect('dbname=chatbox user=postgres password=root host=localhost port=5432')
    cur = conn.cursor()
    
    # Test the exact query the planner would generate for "How many properties?"
    print("\n=== Testing: 'How many properties?' ===\n")
    
    # The planner detects: AGGREGATE with COUNT, table=property_details
    print("1. Attempting COUNT on non_spatial.property_details...")
    try:
        cur.execute("SELECT COUNT(*) FROM non_spatial.property_details")
        count = cur.fetchone()[0]
        print(f"   ✅ Count result: {count} properties")
    except Exception as e:
        print(f"   ❌ Error: {e}")
    
    # Check table structure
    print("\n2. Checking property_details columns...")
    try:
        cur.execute("""
            SELECT column_name, data_type 
            FROM information_schema.columns 
            WHERE table_schema='non_spatial' AND table_name='property_details'
            LIMIT 10
        """)
        cols = cur.fetchall()
        if cols:
            print("   Columns found:")
            for col, dtype in cols:
                print(f"     - {col} ({dtype})")
        else:
            print("   ❌ No columns found!")
    except Exception as e:
        print(f"   ❌ Error: {e}")
    
    # Test waterbodies
    print("\n3. Attempting COUNT on spatial.waterbodies...")
    try:
        cur.execute("SELECT COUNT(*) FROM spatial.waterbodies")
        count = cur.fetchone()[0]
        print(f"   ✅ Count result: {count} waterbodies")
    except Exception as e:
        print(f"   ❌ Error: {e}")
    
    # Test if parcels table exists
    print("\n4. Checking for parcels table...")
    try:
        cur.execute("""
            SELECT table_schema, table_name 
            FROM information_schema.tables 
            WHERE table_name = 'parcels'
        """)
        result = cur.fetchall()
        if result:
            print(f"   ✅ Parcels found: {result}")
        else:
            print(f"   ⚠️  Parcels table NOT FOUND")
            print(f"      Available spatial tables: baselayer, jurisdiction, users, waterbodies, zipcode")
    except Exception as e:
        print(f"   ❌ Error: {e}")
    
    cur.close()
    conn.close()
    
except Exception as e:
    print(f"\n❌ Database connection error: {e}")
    sys.exit(1)
