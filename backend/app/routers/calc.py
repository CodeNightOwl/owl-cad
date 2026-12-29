# -*- coding: utf-8 -*-
"""机械设计选型计算器 API。"""
from fastapi import APIRouter, Body, Depends, HTTPException

from .. import calc
from ..models import User
from ..security import get_current_user

router = APIRouter(prefix="/api/calc", tags=["calc"])


@router.get("")
def calc_list(user: User = Depends(get_current_user)):
    return {"calculators": calc.list_calculators(), "disclaimer": calc.DISCLAIMER}


@router.post("/{key}")
def calc_run(key: str, data: dict = Body(default={}), user: User = Depends(get_current_user)):
    inputs = data.get("inputs") if isinstance(data, dict) else {}
    res = calc.compute(key, inputs if isinstance(inputs, dict) else {})
    if res is None:
        raise HTTPException(status_code=404, detail="计算器不存在")
    return res
