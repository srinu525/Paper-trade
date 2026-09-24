
import asyncio
import json
import websockets

# This is a sample script to subscribe to LTP for a given instrument.
# You need to run this script before you can place an order for the instrument via the webhook.
#
# Usage:
# python backend/scripts/subscribe_ltp.py <api_key> <exchange_segment> <instrument_token>
#
# Example:
# python backend/scripts/subscribe_ltp.py sk_V5viShXYMBmxZqS869rXRtjU5fsWatQInsp9DzvEHqM NSE 2885
#

async def subscribe_ltp(api_key, exch_seg, token):
    """
    Connects to the WebSocket endpoint and subscribes to LTP for a given instrument.
    """
    # The user needs to make sure the backend is running and the WebSocket is available at this address.
    uri = f"ws://localhost:8000/ws/ltp?token={api_key}"
    
    async with websockets.connect(uri) as websocket:
        # The subscription message to send to the server.
        subscription_message = {
            "type": "set",
            "items": [
                {
                    "exch_seg": exch_seg,
                    "token": token
                }
            ]
        }
        
        # Send the subscription message.
        await websocket.send(json.dumps(subscription_message))
        print(f"Subscribed to {exch_seg}:{token}")

        # Keep the connection alive and listen for messages.
        while True:
            try:
                message = await websocket.recv()
                print(f"Received message: {message}")
            except websockets.exceptions.ConnectionClosed:
                print("Connection closed.")
                break

if __name__ == "__main__":
    import sys
    if len(sys.argv) != 4:
        print("Usage: python backend/scripts/subscribe_ltp.py <api_key> <exchange_segment> <instrument_token>")
        sys.exit(1)

    api_key = sys.argv[1]
    exch_seg = sys.argv[2]
    token = sys.argv[3]

    asyncio.run(subscribe_ltp(api_key, exch_seg, token))
