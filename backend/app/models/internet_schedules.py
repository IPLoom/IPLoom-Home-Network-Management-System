from pydantic import BaseModel, ConfigDict, Field
from typing import Optional, List
from datetime import datetime

_TIME_PATTERN = r"^([01]\d|2[0-3]):[0-5]\d$"
_DAYS_PATTERN = r"^[0-6](,[0-6])*$"

class DeviceBlockScheduleBase(BaseModel):
    name: Optional[str] = None
    start_time: str
    end_time: str
    days: str
    enabled: bool = True

class DeviceBlockScheduleCreate(DeviceBlockScheduleBase):
    device_id: str
    start_time: str = Field(..., pattern=_TIME_PATTERN) # HH:MM (00:00-23:59)
    end_time: str = Field(..., pattern=_TIME_PATTERN)   # HH:MM (00:00-23:59)
    days: str = Field(..., pattern=_DAYS_PATTERN)       # 0,1,2,3,4,5,6

class DeviceBlockScheduleUpdate(BaseModel):
    name: Optional[str] = None
    start_time: Optional[str] = Field(None, pattern=_TIME_PATTERN)
    end_time: Optional[str] = Field(None, pattern=_TIME_PATTERN)
    days: Optional[str] = Field(None, pattern=_DAYS_PATTERN)
    enabled: Optional[bool] = None

class DeviceBlockScheduleRead(DeviceBlockScheduleBase):
    id: str
    device_id: str
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)
