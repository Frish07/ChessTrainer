// Offline report aggregator. Reads the Python engine's review records as JSON.
package main

import (
 "encoding/json"
 "fmt"
 "os"
)

type Move struct {
 Ply int `json:"ply"`
 Grade string `json:"grade"`
 Loss *int `json:"loss"`
}
type Stats struct {
 Moves int `json:"moves"`
 MeanLoss *float64 `json:"mean_loss"`
 Grades map[string]int `json:"grades"`
}
func aggregate(rows []Move, parity int) Stats {
 s:=Stats{Grades:map[string]int{}}
 total,n:=0,0
 for _,r:=range rows {
  if r.Ply%2!=parity {continue}
  s.Moves++;s.Grades[r.Grade]++
  if r.Loss!=nil {total+=*r.Loss;n++}
 }
 if n>0 {m:=float64(total)/float64(n);s.MeanLoss=&m}
 return s
}
func main(){
 var rows []Move
 if err:=json.NewDecoder(os.Stdin).Decode(&rows);err!=nil {fmt.Fprintln(os.Stderr,err);os.Exit(1)}
 if err:=json.NewEncoder(os.Stdout).Encode(map[string]Stats{"white":aggregate(rows,1),"black":aggregate(rows,0)});err!=nil {fmt.Fprintln(os.Stderr,err);os.Exit(1)}
}
