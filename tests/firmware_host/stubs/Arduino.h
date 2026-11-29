#pragma once
#include <string>
#include <cstdint>
#include <cstdlib>
#include <algorithm>
#include <cstdio>
#define PROGMEM
#define HIGH 1
#define LOW 0
#define OUTPUT 1
#define HTTP_GET 0
#define HTTP_POST 1
#define HTTP_OPTIONS 2
enum { WL_CONNECTED=3, WIFI_STA=1 };
struct String { std::string s; String(){} String(const char*c):s(c){} String(const std::string&c):s(c){}
  String(int v):s(std::to_string(v)){} String(unsigned v):s(std::to_string(v)){} String(unsigned long v):s(std::to_string(v)){} String(long v):s(std::to_string(v)){}
  String(float v,int d):s(std::to_string(v)){}
  size_t length() const {return s.size();} char operator[](size_t i) const {return s[i];}
  int indexOf(const String&o,int f=0) const {auto p=s.find(o.s,f);return p==std::string::npos?-1:(int)p;}
  int indexOf(char c,int f=0) const {auto p=s.find(c,f);return p==std::string::npos?-1:(int)p;}
  String substring(int a,int b) const {return String(s.substr(a,b-a));}
  const char* c_str() const {return s.c_str();}
  String& operator+=(const String&o){s+=o.s;return *this;} String& operator+=(char c){s+=c;return *this;}
  bool operator==(const char*c) const {return s==c;} bool operator==(const String&o) const {return s==o.s;}
  bool operator!=(const char*c) const {return s!=c;} bool operator!=(const String&o) const {return s!=o.s;} };
inline String operator+(const String&a,const String&b){return String(a.s+b.s);}
inline String operator+(const char*a,const String&b){return String(std::string(a)+b.s);}
inline String operator+(const String&a,const char*b){return String(a.s+b);}
#define min(a,b) (((a)<(b))?(a):(b))
#define max(a,b) (((a)>(b))?(a):(b))
template<class T,class U,class V> T constrain(T v,U a,V b){return v<(T)a?(T)a:(v>(T)b?(T)b:v);}
uint32_t millis(); void pinMode(int,int); void digitalWrite(int,int); void delay(unsigned long);
struct SerialC{void begin(int){} void println(const char*){} void println(){} void print(const char*){} template<class T> void print(T){} template<class T> void println(T){} };
extern SerialC Serial;
