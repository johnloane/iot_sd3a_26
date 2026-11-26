from fastapi import FastAPI, Request, HTTPException, status, Depends
from fastapi.templating import Jinja2Templates
from fastapi.staticfiles import StaticFiles
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException
from schemas import ReadingCreate, ReadingResponse, ReadingUpdate, UserCreate, UserResponse, UserUpdate
from typing import Annotated
from sqlalchemy import select
from sqlalchemy.orm import Session
import models
from database import Base, engine, get_db
from contextlib import asynccontextmanager
from fastapi.exception_handlers import (http_exception_handler, request_validation_exception_handler)
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload # eager loading
from routers import readings, users



sensor_readings: list[dict] = [
    {
        "id": 1,
        "sensor" : "temp",
        "content" : 21.0,
        "date_timestamp" : "Sept 21, 2026, 13:00"
    },
    {
         "id": 2,
        "sensor" : "lux",
        "content" : 100,
        "date_timestamp" : "Sept 21, 2026, 13:05"
    }
]

@asynccontextmanager
async def lifespan(_app: FastAPI):
    # Startup
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    yield
    #Shutdown
    await engine.dispose()

app = FastAPI(lifespan=lifespan)

templates = Jinja2Templates(directory="templates")

app.include_router(users.router, prefix="/api/users", tags=["users"])
app.include_router(readings.router, prefix="/api/readings", tags=["readings"])


app.mount("/static", StaticFiles(directory="static"), name="static")
app.mount("/media", StaticFiles(directory="media"), name = "media")

@app.get("/", include_in_schema=False, name="home")
@app.get("/temp_sensor_readings", include_in_schema=False, name = "temp_sensor_readings")
async def home(request: Request, db: Annotated[AsyncSession, Depends(get_db)]):
    result = await db.execute(select(models.Reading).options(selectinload(models.Reading.author)).order_by(models.Reading.datetimestamp.desc()),)
    readings = result.scalars().all()
    return templates.TemplateResponse(request, "home.html", {"sensor_readings":readings, "title":"IoT sensor readings"})


@app.get("/readings/{reading_id}", include_in_schema=False)
async def reading_page(request: Request, reading_id: int, db: Annotated[AsyncSession, Depends(get_db)]):
    result = await db.execute(select(models.Reading).options(selectinload(models.Reading.author)).where(models.Reading.id == reading_id))
    reading = result.scalars().first()
    if reading:
        title = reading.name[:50]
        return templates.TemplateResponse(request, "reading.html",{"reading":reading, "title":title})
    raise HTTPException(status_code = status.HTTP_404_NOT_FOUND, detail="Sensor reading not found")



    



@app.get("/user/{user_id}/readings", include_in_schema=False, name="user_readings")
async def user_readings_page(request: Request, user_id:int, db: Annotated[AsyncSession, Depends(get_db)]):
    result = await db.execute(select(models.User).where(models.User.id == user_id))
    user = result.scalars().first()
    if not user:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")
    result = await db.execute(select(models.Reading).options(selectinload(models.Reading.author)).where(models.Reading.user_id == user_id).order_by(models.Reading.datetimestamp.desc()))
    readings = result.scalars().all()
    return templates.TemplateResponse(request, "user_readings.html", {"readings":readings, "user":user, "title":f"{user.username}'s readings"})


@app.exception_handler(StarletteHTTPException)
async def general_http_exception_handler(request:Request, exception: StarletteHTTPException):
    
    if request.url.path.startswith("/api"):
        return await http_exception_handler(request, exception)
    message = (
            exception.detail
            if exception.detail
            else "An error occurred. Please check your request and try again"
        )
    return templates.TemplateResponse(
        request,
        "error.html",
        {
            "status_code" : exception.status_code,
            "title" : exception.status_code,
            "message" : message,
        },
        status_code = exception.status_code,
    )
    
    
@app.exception_handler(RequestValidationError)
async def validation_exception_handler(request:Request, exception:RequestValidationError):
    if request.url.path.startswith("/api"):
        return await request_validation_exception_handler(request, exception)
    return templates.TemplateResponse(
        request,
        "error.html",
        {
            "status_code" : status.HTTP_422_UNPROCESSABLE_CONTENT,
            "title" : status.HTTP_422_UNPROCESSABLE_CONTENT,
            "message" : "Invalid request. Please check your input and try again",
        },
        status_code = status.HTTP_422_UNPROCESSABLE_CONTENT,
    )
