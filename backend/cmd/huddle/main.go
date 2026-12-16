package main

import (
	"context"
	"encoding/json"
	"flag"
	"fmt"
	"log"
	"net/http"
	"os"
	"time"

	"huddle/backend/internal/envfile"
	"huddle/backend/internal/httpapi"
	"huddle/backend/internal/store"
)

func main() {
	question := flag.String("question", "", "question_id to grade")
	answer := flag.String("answer", "", "submitted player name")
	serve := flag.Bool("serve", false, "run the HTTP API instead of grading one answer")
	addr := flag.String("addr", ":8080", "listen address for -serve")
	flag.Usage = func() {
		fmt.Fprintf(flag.CommandLine.Output(), `Grade a player-name submission against a question's answer pool.

Usage:
  huddle -question QUESTION_ID -answer "Player Name"
  huddle -serve [-addr :8080]

POST /v1/answers/check
  {"question_id":"...","answer":"..."}

DATABASE_URL is read from the environment or the repo .env file.
`)
	}
	flag.Parse()

	envfile.LoadNearest()
	ctx, cancel := context.WithTimeout(context.Background(), 30*time.Second)
	catalog, err := store.Load(ctx, os.Getenv("DATABASE_URL"))
	cancel()
	if err != nil {
		log.Fatalf("load question bank: %v", err)
	}

	if *serve {
		srv := &http.Server{
			Addr:              *addr,
			Handler:           httpapi.New(catalog),
			ReadHeaderTimeout: 5 * time.Second,
		}
		log.Printf("listening on %s (%d players, %d questions)", *addr, catalog.PlayerCount(), catalog.QuestionCount())
		if err := srv.ListenAndServe(); err != nil && err != http.ErrServerClosed {
			log.Fatal(err)
		}
		return
	}
	if *question == "" {
		flag.Usage()
		os.Exit(2)
	}
	result, err := catalog.Check(*question, *answer)
	if err != nil {
		log.Fatal(err)
	}
	enc := json.NewEncoder(os.Stdout)
	enc.SetEscapeHTML(false)
	enc.SetIndent("", "  ")
	if err := enc.Encode(result); err != nil {
		log.Fatal(err)
	}
}
