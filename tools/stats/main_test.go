package main
import "testing"
func TestAggregate(t *testing.T) {
 x:=40
 s:=aggregate([]Move{{1,"Хороший",&x},{2,"Лучший",nil},{3,"Мат",nil}},1)
 if s.Moves!=2 || *s.MeanLoss!=40 || s.Grades["Мат"]!=1 {t.Fatal(s)}
}
