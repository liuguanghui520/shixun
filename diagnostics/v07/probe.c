/* Host simulation. There is no network, motor driver, or peripheral I/O. */
#include <assert.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

typedef uint8_t u8;
typedef uint16_t u16;
#define MQTT_CLIENTID "stub"
#define MQTT_USARNAME "000000000000000000000000_CSP07Bridge01"
#define MQTT_PASSWD "stub"
#define __disable_irq()
#define __enable_irq()
#define __get_PRIMASK() 0
#define TIM_GetITStatus(...) 1
#define TIM_ClearITPendingBit(...)
#define RESET 0
#define LED1_ON()
#define LED2_ON()
#define LED3_ON()
#define LED4_ON()
#define LED1_OFF()
#define LED2_OFF()
#define LED3_OFF()
#define LED4_OFF()
#define LCD_Fill(...)
#define LCD_ShowString(...)
#define Can_Send_Msg(...)

static int motor, armed, wire, carReportNow, heart, carDuty, LampST;
static uint8_t wifiReady = 1;
static char A_JSON_Tree[512]; /* size the sample safely, compare with board capacity below */
static void CarRun_SetEnable(int on) { if (!on) motor = 0; }
static void CarRun_Forward(int pwm) { motor = pwm; }
static void CarRun_Back(int pwm) { motor = -pwm; }
static void CarRun_Arc(int pwm, int steer) { motor = pwm; }
static void GetSensorData(void) {}
static void Setup_JSON_Tree_JX(void);
static struct { int SR, DR; } uart = {1, 0};
#define USART3 (&uart)
#define USART_FLAG_RXNE 1
#define USART_FLAG_ORE 2
#define USART_FLAG_NE 4
#define USART_FLAG_FE 8
#define USART_FLAG_PE 16
#include "ring.inc"
static int tls17_up(void) { return 1; }
static void tls17_stop(void) {}
static int tls17_write(const uint8_t *data, uint16_t len) { wire += len; return 0; }
static int tls17_read(uint8_t *data, uint16_t len) { return usart3_ReadBuf(data, len); }
static uint32_t PatrolClock_GetMs(void) { static uint32_t t; return ++t; }
uint8_t WIFI_IsReady(void);
static int debug_bytes;
#define printf(...) (debug_bytes += snprintf(NULL, 0, __VA_ARGS__))
#include "logic.inc"
#undef printf

void Engine_Apply(uint8_t on) { armed = on; }
void Lamp_Apply(uint8_t on) { LampST = on; }
int Patrol_EngineArmed(void) { return armed; }
int Patrol_MotorActive(void) { return motor != 0; }
void Patrol_StopMotor(void) { Patrol_StopLease(); motor = 0; }
static void Setup_JSON_Tree_JX(void) {
    snprintf(A_JSON_Tree, sizeof A_JSON_Tree, JSON_Tree_Format, "22.0", "55.0",
             "61", "0", "0", "OFF", "ON", "OFF", "0", "0", "0", "0",
             "OFF", "OFF", "OFF", "0", "ENGIN");
}

/* One PUBLISH per input row. Ignore TLS framing and assume all issued commands
   arrive, even when REST receipts time out. This is a load model, not a trace. */
static void queue_test(char *topic, int service) {
    int at, t = 0, available = 0, stops = 0, accepted = 0, first_overflow = -1;
    char payload[512], received[512], channel[160];
    uint8_t pkt[1024];
    while (scanf("%d %511s", &at, payload) == 2) {
        for (; available < at; available += 10) {
            int was_moving = motor;
            TIM5_IRQHandler();
            if (was_moving && !motor) {
                ++stops;
                printf("  watchdog_ms=%d lastResult=%s\n", available + 10, result);
            }
            if (available + 10 < t) continue;
            if (MQTT_RecvCmd(channel, sizeof channel, received, sizeof received) > 0) {
                Parse_HuaweiCmd(channel, received);
                MQTT_report();
                accepted++;
                t = available + 10 + service;
            }
        }
        uint16_t size = mqtt_BuildPublishPacket(pkt, topic, payload);
        for (unsigned i = 0; i < size; i++) {
            uart.DR = pkt[i];
            USART3_IRQHandler();
        }
        if (rxOverflow && first_overflow < 0) first_overflow = at;
    }
    printf("  service_ms=%d accepted=%d overflow=%d first_overflow_ms=%d "
           "stops=%d wifi=%d reported_link=%d\n",
           service, accepted, rxOverflow, first_overflow, stops, WIFI_IsReady(), transport);
}

int main(int argc, char **argv) {
    int now = 0, at, stops = 0, measured = 0;
    char topic[] = "$oc/devices/" MQTT_USARNAME "/sys/commands/request_id="
                   "00000000-0000-0000-0000-000000000000";
    char payload[512];
    mqtt_connected = 1; /* start with an established session */
    if (argc == 2 && atoi(argv[1])) {
        queue_test(topic, atoi(argv[1]));
        return 0;
    }
    while (scanf("%d %511s", &at, payload) == 2) {
        while (now + 10 <= at) {
            int was_moving = motor;
            TIM5_IRQHandler();
            now += 10;
            if (was_moving && !motor) {
                ++stops;
                printf("  watchdog_ms=%d lastResult=%s engine=%d mqtt=%d next_ms=%d\n",
                       now, result, armed, mqtt_connected, at);
            }
        }
        wire = debug_bytes = carReportNow = 0;
        Parse_HuaweiCmd(topic, payload);
        assert(!strcmp(result, "OK") && carReportNow);
        MQTT_report();
        if (strstr(payload, "MoveCtrl")) {
            assert(motor == 10);
            if (!measured++) {
                /* Include duplicate command logs and JSON print. Exclude PWR,
                   DIAG, other logs, TLS overhead, LCD updates and CPU time. */
                debug_bytes += snprintf(NULL, 0, "[CMD TOPIC] %s\r\n[CMD PAYLOAD] %s\r\n%s",
                                        topic, payload, A_JSON_Tree);
                printf("  MQTT_bytes=%d debug_bytes=%d modeled_ms=%.1f\n",
                       wire, debug_bytes, 10 + 18 + 1 + 10*5 + (wire + debug_bytes)/11.52);
            }
        }
    }
    assert(measured);
    rxOverflow = 1;
    wire = 0;
    MQTT_report();
    printf("  stops=%d injected_overflow: wifi=%d reported_link=%d bytes_sent=%d\n",
           stops, WIFI_IsReady(), transport, wire);
    assert(!WIFI_IsReady() && transport && !wire);
    return 0;
}
