import httpx
import respx

from iceroot_assistant.api import IceRootAPI


@respx.mock
async def test_network_request_contains_identifier() -> None:
    route = respx.post("https://api-testnet.iceroot.com/api/network/status").mock(
        return_value=httpx.Response(200, json={"metadata": {"round": 42}})
    )
    api = IceRootAPI("https://api-testnet.iceroot.com")
    try:
        reply = await api.network_status()
    finally:
        await api.close()
    assert reply["metadata"]["round"] == 42
    assert (
        route.calls[0].request.content
        == b'{"network_identifier":{"blockchain":"iceroot","network":"testnet"}}'
    )
