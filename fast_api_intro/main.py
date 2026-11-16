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

app.mount("/static", StaticFiles(directory="static"), name="static")
app.mount("/media", StaticFiles(directory="media"), name = "media")

@app.get("/", include_in_schema=False, name="home")
@app.get("/temp_sensor_readings", include_in_schema=False, name = "temp_sensor_readings")
async def home(request: Request, db: Annotated[AsyncSession, Depends(get_db)]):
    result = await db.execute(select(models.Reading).options(selectinload(models.Post.author)),)
    readings = result.scalars().all()
    return templates.TemplateResponse(request, "home.html", {"sensor_readings":readings, "title":"IoT sensor readings"})


@app.get("/readings/{reading_id}", include_in_schema=False)
async def reading_page(request: Request, reading_id: int, db: Annotated[AsyncSession, Depends(get_db)]):
    result = await db.execute(select(models.Reading).options(selectinload(models.Post.author)).where(models.Reading.id == reading_id))
    reading = result.scalars().first()
    if reading:
        title = reading.name[:50]
        return templates.TemplateResponse(request, "reading.html",{"reading":reading, "title":title})
    raise HTTPException(status_code = status.HTTP_404_NOT_FOUND, detail="Sensor reading not found")


@app.put("/api/readings/{reading_id}", response_model=ReadingResponse)
async def update_reading_full(
    reading_id : int,
    reading_data : ReadingCreate,
    db: Annotated[AsyncSession, Depends(get_db)],
):
    result = await db.execute(select(models.Reading).options(selectinload(models.Post.author)).where(models.Reading.id == reading_id))
    reading = result.scalars().first()
    if not reading:
        raise HTTPException(status_code = status.HTTP_404_NOT_FOUND, detail="Reading not found")
    if reading_data.user_id != reading.user_id:
        result = db.execute(select(models.User).where(models.User.id == reading_data.user_id))
        user = result.scalars().first()
        if not user:
            raise HTTPException(status_code = status.HTTP_404_NOT_FOUND, detail="Reading not found")
    reading.name = reading_data.name
    reading.value = reading_data.value
    reading.user_id  = reading_data.user_id
    await db.commit()
    await db.refresh(reading, attribute_names=["author"])
    return reading


@app.patch("/api/readings/{reading_id}", response_model = ReadingResponse)
async def update_reading_partial(
    reading_id: int,
    reading_data: ReadingUpdate,
    db: Annotated[AsyncSession, Depends(get_db)],
):
    result = await db.execute(select(models.Reading).options(selectinload(models.Post.author)).where(models.Reading.id == reading_id))
    reading = result.scalars().first()
    if not reading:
        raise HTTPException(status_code = status.HTTP_404_NOT_FOUND, detail="Reading not found")
    update_data = reading_data.model_dump(exclude_unset=True)
    for field, value in update_data.items():
        setattr(reading, field, value)
    await db.commit()
    await db.refresh(reading, attribute_names=["author"])
    return reading


@app.delete("/api/readings/{reading_id}", status_code = status.HTTP_204_NO_CONTENT)
async def delete_reading(reading_id: int, db: Annotated[AsyncSession, Depends(get_db)],):
    result = await db.execute(select(models.Reading).where(models.Reading.id == reading_id))
    reading = result.scalars().first()
    if not reading:
        raise HTTPException(status_code = status.HTTP_404_NOT_FOUND, detail="Reading not found")
    await db.delete(reading)
    await db.commit()
    



@app.get("/user/{user_id}/readings", include_in_schema=False, name="user_readings")
async def user_readings_page(request: Request, user_id:int, db: Annotated[AsyncSession, Depends(get_db)]):
    result = await db.execute(select(models.User).where(models.User.id == user_id))
    user = result.scalars().first()
    if not user:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")
    result = await db.execute(select(models.Reading).options(selectinload(models.Post.author)).where(models.Reading.user_id == user_id))
    readings = result.scalars().all()
    return templates.TemplateResponse(request, "user_readings.html", {"readings":readings, "user":user, "title":f"{user.username}'s readings"})

@app.post("/api/user", response_model=UserResponse, status_code = status.HTTP_201_CREATED)
async def create_user(user : UserCreate, db: Annotated[AsyncSession, Depends(get_db)]):
    result = await db.execute(select(models.User).where(models.User.username == user.username))
    existing_user = result.scalars().first()
    if existing_user:
        raise HTTPException(status_code = status.HTTP_400_BAD_REQUEST, detail="Username already exists")
    result = await db.execute(select(models.User).where(models.User.email == user.email))
    existing_email = result.scalars().first()
    if existing_email:
        raise HTTPException(status_code = status.HTTP_400_BAD_REQUEST, detail="Email already exists")
    new_user = models.User(
        username = user.username,
        email = user.email
    )
    db.add(new_user) # Do not need await as not happening on db
    await db.commit()
    await db.refresh(new_user)
    return new_user

@app.get("/api/user/{user_id}", response_model = UserResponse)
async def get_user(user_id: int, db: Annotated[AsyncSession, Depends(get_db)]):
    result = await db.execute(select(models.User).where(models.User.id == user_id))
    user = result.scalars().first()
    if user:
        return user
    raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")


@app.patch("/api/user/{user_id}", response_model = UserResponse)
async def update_user(
    user_id: int,
    user_update: UserUpdate,
    db: Annotated[AsyncSession, Depends(get_db)]
):
    result = await db.execute(select(models.User).where(models.User.id == user_id))
    user = result.scalars().first()
    if not user:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")
    if user_update.username is not None and user_update.username != user.username:
        result = await db.execute(select(models.User).where(models.User.username == user_update.username))
        existing_user = result.scalars().first()
        if existing_user:
            raise HTTPException(status_code = status.HTTP_400_BAD_REQUEST,
                                detail="Username already exists")
    if user_update.email is not None and user_update.email != user.email:
        result = db.execute(select(models.User).where(models.User.email == user_update.email))
        existing_email = result.scalars().first()
        if existing_email:
            raise HTTPException(status_code = status.HTTP_400_BAD_REQUEST,
                            detail="Username already exists")
    if user_update.username is not None:
        user.username = user_update.username
    if user_update.email is not None:
            user.email = user_update.email 
    if user_update.image_file is not None:
            user.image_file = user_update.image_file
    await db.commit()
    await db.refresh(user)
    return user

@app.delete("/api/user/{user_id}", status_code = status.HTTP_204_NO_CONTENT)
async def delete_user(user_id:int, db: Annotated[AsyncSession, Depends(get_db)]):
    result = await db.execute(select(models.User).where(models.User.id == user_id))
    user = result.scalars().first()
    if not user:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")
    await db.delete(user)
    await db.commit()
    
    

@app.get("/api/user/{user_id}/readings", response_model = list[ReadingResponse])
async def get_user_readings(user_id:int, db: Annotated[AsyncSession, Depends(get_db)]):
    result = await db.execute(select(models.User).options(selectinload(models.Post.author)).where(models.User.id == user_id))
    user = result.scalars().first()
    if not user:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")
    result = await db.execute(select(models.Reading).options(selectinload(models.Post.author)).where(models.Reading.user_id == user_id))
    readings = result.scalars().all()
    return readings
        

@app.get("/api/sensor_readings", response_model=list[ReadingResponse])
async def get_sensor_readings(db: Annotated[AsyncSession, Depends(get_db)]):
    result = await db.execute(select(models.Reading.options(selectinload(models.Post.author))))
    sensor_readings = result.scalars().all()
    return sensor_readings


@app.get("/api/readings/{reading_id}", response_model=ReadingResponse)

async def get_reading(reading_id: int, db: Annotated[AsyncSession, Depends(get_db)]):
    result = await db.execute(select(models.Reading).where(models.Reading.id == reading_id))
    reading = result.scalars().first()
    if reading:
        return reading
    raise HTTPException(status_code = status.HTTP_404_NOT_FOUND, detail="Sensor reading not found")

@app.post("/api/readings", response_model=ReadingResponse, status_code=status.HTTP_201_CREATED)
async def create_reading(reading: ReadingCreate, db: Annotated[AsyncSession, Depends(get_db)]):
    result = await db.execute(select(models.User).options(selectinload(models.Reading.author)).where(models.User.id == Reading.user_id))
    user = result.scalars().first()
    if not user:
        raise HTTPException(status_code = status.HTTP_404_NOT_FOUND, detail="User reading not found")
    new_reading = models.Reading(
        name = reading.name,
        value = reading.value,
        user_id =  reading.user_id
    )
    db.add(new_reading)
    await db.commit()
    await db.refresh(new_reading, attribute_names=["author"])
    return new_reading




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
