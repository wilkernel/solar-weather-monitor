// Ponto de entrada do worker: consome leituras brutas do Kafka, calcula as
// métricas fotovoltaicas e envia o resultado para a API e para o Kafka.
package main

import (
	"context"
	"errors"
	"os"
	"os/signal"
	"strings"
	"syscall"
	"time"

	"github.com/wilkernel/solar-weather-monitor/worker-go/application/services"
	"github.com/wilkernel/solar-weather-monitor/worker-go/application/usecases"
	infrahttp "github.com/wilkernel/solar-weather-monitor/worker-go/infra/http"
	"github.com/wilkernel/solar-weather-monitor/worker-go/infra/messaging"
	"github.com/wilkernel/solar-weather-monitor/worker-go/internal/config"
	"github.com/wilkernel/solar-weather-monitor/worker-go/internal/logger"
)

const (
	connectAttempts = 10
	connectBackoff  = 5 * time.Second
)

func main() {
	cfg := config.Load()
	log := logger.New(cfg.LogLevel, cfg.LogFormat)
	brokers := strings.Split(cfg.KafkaBootstrapServers, ",")

	ctx, stop := signal.NotifyContext(context.Background(), syscall.SIGINT, syscall.SIGTERM)
	defer stop()

	producer, err := withRetry(ctx, log, "producer Kafka", func() (*messaging.KafkaProducer, error) {
		return messaging.NewKafkaProducer(brokers)
	})
	if err != nil {
		log.Fatal("não foi possível conectar o producer Kafka", map[string]interface{}{"error": err.Error()})
	}
	defer producer.Close()

	consumer, err := withRetry(ctx, log, "consumer Kafka", func() (*messaging.KafkaConsumer, error) {
		return messaging.NewKafkaConsumer(brokers, cfg.KafkaGroupID)
	})
	if err != nil {
		log.Fatal("não foi possível conectar o consumer Kafka", map[string]interface{}{"error": err.Error()})
	}
	defer consumer.Close()

	apiClient := infrahttp.NewAPIClient(cfg.APIURL, cfg.APITimeout, cfg.APIMaxRetries)

	useCase := usecases.NewProcessReadingUseCase(
		services.NewValidator(),
		services.NewPVMetricsCalculator(),
		producer,
		apiClient,
	)

	health := infrahttp.NewHealthCheckServer(cfg.HealthcheckPort, consumer.IsConnected, apiClient.IsHealthy)
	if err := health.Start(); err != nil {
		log.Fatal("falha ao iniciar healthcheck", map[string]interface{}{"error": err.Error()})
	}

	log.Info("worker iniciado", map[string]interface{}{
		"topic":            cfg.KafkaTopicRaw,
		"group_id":         cfg.KafkaGroupID,
		"healthcheck_port": cfg.HealthcheckPort,
	})

	handler := func(message []byte) error {
		if err := useCase.Process(message); err != nil {
			log.Error("falha ao processar mensagem", map[string]interface{}{"error": err.Error()})
			return err
		}
		return nil
	}

	if err := consumer.Consume(ctx, cfg.KafkaTopicRaw, handler); err != nil && !errors.Is(err, context.Canceled) {
		log.Error("consumo interrompido", map[string]interface{}{"error": err.Error()})
	}

	shutdownCtx, cancel := context.WithTimeout(context.Background(), 5*time.Second)
	defer cancel()
	_ = health.Stop(shutdownCtx)

	log.Info("worker encerrado", nil)
	if ctx.Err() == nil {
		os.Exit(1)
	}
}

// withRetry tenta criar a conexão algumas vezes, já que o Kafka costuma subir
// depois do worker no docker compose.
func withRetry[T any](ctx context.Context, log *logger.Logger, name string, connect func() (T, error)) (T, error) {
	var zero T
	var lastErr error
	for attempt := 1; attempt <= connectAttempts; attempt++ {
		conn, err := connect()
		if err == nil {
			return conn, nil
		}
		lastErr = err
		log.Warn("aguardando "+name, map[string]interface{}{
			"attempt": attempt,
			"error":   err.Error(),
		})
		select {
		case <-ctx.Done():
			return zero, ctx.Err()
		case <-time.After(connectBackoff):
		}
	}
	return zero, lastErr
}
