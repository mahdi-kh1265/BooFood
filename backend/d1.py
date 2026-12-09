"""Asynchronous D1 adapter. Batch statements commit atomically in D1."""
from pyodide.ffi import to_js

class D1:
    def __init__(self,binding):self.binding=binding
    def statement(self,sql,params=()):
        return self.binding.prepare(sql).bind(*params) if params else self.binding.prepare(sql)
    async def all(self,sql,params=()):
        result=await self.statement(sql,params).all()
        values=result.results
        return values.to_py() if hasattr(values,'to_py') else values
    async def first(self,sql,params=()):
        value=await self.statement(sql,params).first()
        return value.to_py() if value is not None and hasattr(value,'to_py') else value
    async def run(self,sql,params=()):return await self.statement(sql,params).run()
    async def batch(self,statements):
        return await self.binding.batch(to_js([self.statement(sql,args) for sql,args in statements]))

