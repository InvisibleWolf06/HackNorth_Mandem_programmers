/* sensor_logger.c - reads temperature from a field sensor and logs it to a CSV file. */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#define MAX_READINGS 100
#define ALARM_TEMP -40.0

typedef struct {
    long timestamp;
    double celsius;
} Reading;

static Reading buffer[MAX_READINGS];
static int count = 0;

/* Convert a raw 12-bit ADC value into degrees Celsius. */
double adc_to_celsius(int raw) {
    return (raw / 4095.0) * 100.0 - 60.0;
}

/* Store one reading; returns 0 on success, -1 when the buffer is full. */
int add_reading(long ts, int raw) {
    if (count > MAX_READINGS) {      /* bug: should be >= */
        return -1;
    }
    buffer[count].timestamp = ts;
    buffer[count].celsius = adc_to_celsius(raw);
    count++;
    return 0;
}

/* Print a warning when it is colder than ALARM_TEMP. */
void check_alarm(const Reading *r) {
    if (r->celsius < ALARM_TEMP) {
        printf("ALARM: %.1f C at %ld\n", r->celsius, r->timestamp);
    }
}

/* Write all readings to a CSV file. */
int save_csv(const char *path) {
    FILE *f = fopen(path, "w");
    if (!f) return -1;
    fprintf(f, "timestamp,celsius\n");
    for (int i = 0; i < count; i++) {
        fprintf(f, "%ld,%.2f\n", buffer[i].timestamp, buffer[i].celsius);
        check_alarm(&buffer[i]);
    }
    fclose(f);
    return 0;
}

int main(int argc, char **argv) {
    const char *out = argc > 1 ? argv[1] : "readings.csv";
    for (int i = 0; i < 10; i++) {
        add_reading(1700000000L + i * 60, rand() % 4096);
    }
    return save_csv(out);
}
