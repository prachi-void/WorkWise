"""Local stdio MCP client. HR server identity comes from the application session."""
import asyncio, json, os, sys
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
from .config import BASE_DIR

async def _call(module, name, args, employee_id=None):
    env=dict(os.environ)
    if employee_id: env['ACME_SESSION_EMPLOYEE_ID']=employee_id
    params=StdioServerParameters(command=sys.executable,args=['-m',module],cwd=BASE_DIR,env=env)
    async with stdio_client(params) as (read,write):
        async with ClientSession(read,write) as session:
            await session.initialize()
            result=await session.call_tool(name,args)
            if result.isError: raise RuntimeError('MCP tool failed')
            if result.structuredContent is not None:
                value=result.structuredContent
                return value.get('result',value) if isinstance(value,dict) else value
            blocks=[json.loads(b.text) for b in result.content if b.type=='text']
            return blocks[0] if len(blocks)==1 and isinstance(blocks[0],list) else blocks

def search_policies(query):
    return asyncio.run(asyncio.wait_for(_call('app.mcp_server','search_policies',{'query':query}),timeout=30))

def hr_tool(name, employee_id):
    if name not in ('get_my_leave_balance','get_my_leave_requests'): raise ValueError('Unsupported HR MCP tool')
    return asyncio.run(asyncio.wait_for(_call('app.hr_mcp_server',name,{},employee_id),timeout=30))
