import time
from gpiozero import MotionSensor, PWMOutputDevice

# Configuration
EC2_MQTT_BROKER = "34.253.194.201"
PIR_PIN = 23
BUZZER_PIN = 24
BUZZER_FREQ = 500

alarm_active = False

def beep(buzzer, repeat):
    buzzer.value = 0.5
    time.sleep(0.12)
    buzzer.value = 0
    time.sleep(0.02)
    
    
def on_connect(client, userdata, flags, rc, properties):
    print(f"Connect to EC2 MQTT Broker with result code {rc}")
    client.subscribe("sensor/buzzer")
    
    
def on_message(client, userdata, msg):
    global alarm_active
    if msg.topic == "sensor/buzzer":
        payload = msg.payload.decode()
        alarm_active = (payload == "on")
        print(f"Manual alarm set to {alarm_active}")