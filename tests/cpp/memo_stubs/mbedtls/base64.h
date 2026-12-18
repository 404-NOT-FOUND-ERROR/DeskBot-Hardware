#pragma once
#include <cstddef>
extern "C" int mbedtls_base64_encode(unsigned char*, std::size_t, std::size_t*,
                                      const unsigned char*, std::size_t);
